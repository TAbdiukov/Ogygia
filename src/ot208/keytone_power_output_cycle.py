"""One finite keytone cycle's native zero/FF outputs, without power readback.

Descriptor3 records only the actual queued CPU stores during its first Sleep2.
The low5 controls are authored; upper11, physical power and DSP state stay unknown.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS, med_sleep_head_links_match
from .virtual_keytone_start import (ADDRESS, REQUEST_PC, SLEEP_CALL, SETUP_WRITES,
    FRAME_SP as KEYTONE_SP, MED_TCB)
from .virtual_keytone_cycle import VirtualKeytoneCycle
from . import programming_cycle_request as native_request


REQUEST_COMMIT = 0x0818810A


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 keytone power-output cycle3: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
        for k, v in expected.items())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class KeytonePowerOutputCycle:
    def __init__(self, firmware_data, *, cycle_serial=3, memory_read, registers,
                 keytone_snapshot, programming_snapshot, shutdown_snapshot, stop_snapshot,
                 analog_power_snapshot, afe_start_snapshot, known_gain_word, record_output,
                 device_clock, enabled=False):
        if type(enabled) is not bool or type(cycle_serial) is not int or cycle_serial != 3:
            raise ValueError('Keytone power output requires boolean enable and finite descriptor3')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Keytone power output requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Keytone power-output unlocked image identity mismatch')
        callbacks = (memory_read, registers, keytone_snapshot, programming_snapshot, shutdown_snapshot,
            stop_snapshot, analog_power_snapshot, afe_start_snapshot, known_gain_word, record_output, device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Keytone power output requires complete actual native sources and publication callback')
        self.enabled, self.cycle_serial = enabled, cycle_serial
        self._read, self._regs = memory_read, registers
        self._keytone, self._programming, self._shutdown, self._stop = (
            keytone_snapshot, programming_snapshot, shutdown_snapshot, stop_snapshot)
        self._analog, self._afe, self._gain = analog_power_snapshot, afe_start_snapshot, known_gain_word
        self._record, self._clock = record_output, device_clock
        self._zero = self._ff = self._source_analog = self._source_programming = None
        self._source_shutdown = self._source_stop = self._source_afe = None
        self._sleep_hash = self._request_hash = self._request_ordinal = self._invalid = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address+size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'native proof is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
            'native ordinary-memory source is incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _initial_descriptor(self, programming, stop):
        if type(self) is not KeytonePowerOutputCycle:
            return None
        request=programming.get('captured_native_request') if type(programming) is dict else None
        proof=request.get('initial_followup_request') if type(request) is dict else None
        stop_request=stop.get('request') if type(stop) is dict else None
        address=stop_request.get('address') if type(stop_request) is dict else None
        if proof is None:
            _guard(address is None or type(address) is int and address==0x12749,
                'original-order output lost its actual cycle4 request proof')
            return None
        native_request.validate_descriptor(self._image,stop,proof)
        _guard(proof['source_history_sha256']==request.get('predecessor_history_sha256')
            and proof['source_history_sha256']==programming.get('predecessor_history_sha256'),
            'the actual cycle4 packet lost its complete programming source')
        return proof

    def _initial_wait(self, *, guard=_guard, elapsed=0):
        # Native08101CEC inserts the MED task's embedded timer into a delta
        # list. When MED follows the head, the two deltas account for its wait.
        node=MED_TCB+0x78
        kind,delta,owner,next_node,previous=struct.unpack('<5I',self._ordinary(node,20))
        guard(kind == 0 and delta <= 2 and owner == MED_TCB
            and all(0<p<p+20<=0x100000 and not p&3 for p in (next_node,previous))
            and node not in (next_node,previous) and next_node!=previous,
            'actual embedded MED wait node or bounded native links changed')
        timer_head = self._u32(0x40005EC8)
        if delta == 2 or (delta == 1 and elapsed == 1 and timer_head == node):
            guard(med_sleep_head_links_match(self._ordinary, self._u32, next_node, delay=delta),
                'the actual MED timer head or its application timer links changed')
        else:
            before=struct.unpack('<5I',self._ordinary(previous,20))
            after=struct.unpack('<5I',self._ordinary(next_node,20))
            guard(timer_head==previous and before[0:2]==(1,2-delta)
                and before[3]==node and after[0]==1 and after[4]==node,
                'the actual two-tick delta head and both MED timer backlinks changed')
        start,size=0x08101CEC,0xB0
        guard(self._ordinary(start,size)==self._image[start-0x08000000:start-0x08000000+size],
            'native delta-list insertion code changed')

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        keytone = self._keytone()
        if not (isinstance(keytone, dict) and keytone.get('native_sleep_call') is not None):
            return False
        _guard(self._invalid is None and self._ff is None,
            'this one finite zero/FF output cycle is invalid or spent')
        kind = 'ff' if self._zero is not None else 'zero'
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (PORT, 2, 0xFF if kind == 'ff' else 0, STORE_PC),
            'only the exact fresh native H16 zero then FF stores belong to this finite output cycle')
        proof, sources = self._zero_proof(sp) if kind == 'zero' else self._ff_proof(sp)
        request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        before = sources['analog']
        self._record(cycle_serial=3, kind=kind, request=copy.deepcopy(request))
        rows = [copy.deepcopy(request)] if kind == 'zero' else [copy.deepcopy(self._zero), copy.deepcopy(request)]
        expected = copy.deepcopy(before) | dict(authored_configuration_word=value,
            partial_control_word=dict(representative=value & 0x1F, known_mask=0x1F, unknown_mask=0xFFE0),
            mcu_keytone_cycle_outputs=len(rows), captured_keytone_cycle_outputs=rows)
        if self._analog() != expected or _digest(self._analog()) != _digest(expected):
            self._invalid = dict(reason=kind+' publication changed old evidence or low5 knowledge')
            _guard(False, 'publication must append only its actual request and preserve all unknown upper11')
        if kind == 'ff':
            self._ff = request
            return True
        self._source_analog, self._source_programming = copy.deepcopy(before), copy.deepcopy(sources['programming'])
        self._source_shutdown, self._source_stop, self._source_afe = (
            copy.deepcopy(sources[k]) for k in ('shutdown', 'stop', 'afe'))
        self._sleep_hash, self._request_hash = proof['keytone_sleep_call_sha256'], proof['keytone_request_sha256']
        self._request_ordinal, self._zero = proof['keytone_request_write_ordinal'], request
        return True

    def _ff_proof(self, sp):
        expected = (0xFF, PORT, 0, FRAME_SP, 0x45B24, 0x45B64, 0, 0, 0x13, 1,
            0x400054B0, 0x40007BD4, 0x080D9651, FRAME_SP, 0x080D9785, STORE_PC)
        _guard(type(sp) is int and sp == FRAME_SP
            and all(type(self._regs(n)) is int and self._regs(n) == value for n, value in enumerate(expected)),
            'actual third-keytone FF operands, queued writer or native caller changed')
        programming,stop=self._programming(),self._stop()
        descriptor=self._initial_descriptor(programming,stop)
        initial_order=descriptor is not None
        queue=(7,7,PORT,255,PORT,0,PORT,255,PORT,0) if initial_order else (
            6,6,PORT,0,PORT,255,PORT,0,PORT,255)
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',
                *queue)
            and self._ordinary(0x45BAC, 72) == struct.pack('<18I', 0x10, 0, 7, 7,
                *(0x08184AF9, 0x20040, 0x080D97F5, 0)*3, 0x08184AF9, 0x20040)
            and self._ordinary(FRAME_SP+0x10, 24) == struct.pack('<6I', PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP+0x44) == 0x40003255,
            'actual AM7/7, wrapped FF6/6 queue, cleared flags or native copied manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x081840B6, 0x132), (0x081AD108, 0x10),
            (0x081880E6, 0x56), (0x08101B04, 0x28)):
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                'native FF/gain producer, queued writer, first wait or caller code changed')
        gain = self._gain()
        _guard(type(gain) is int and gain == 0x44, 'actual authored gain44 is required before this FF')
        sources = dict(keytone=self._keytone(), programming=programming, shutdown=self._shutdown(),
            stop=stop, analog=self._analog(), afe=self._afe())
        keytone, programming, shutdown, stop, analog, afe = (sources[k] for k in
            ('keytone', 'programming', 'shutdown', 'stop', 'analog', 'afe'))
        request, sleep = self._native_token(keytone, programming)
        _guard(_matches(self._zero, dict(address=PORT, width=2, value=0, pc=STORE_PC))
            and isinstance(self._zero.get('proof'), dict)
            and self._request_hash == _digest(request) and self._sleep_hash == _digest(sleep)
            and type(self._request_ordinal) is int and self._request_ordinal == request['write_ordinal']
            and all(isinstance(state, dict) for state in (self._source_analog, self._source_programming,
                self._source_shutdown, self._source_stop, self._source_afe)),
            'FF requires this actor\'s actual prior zero and unchanged fresh request/first Sleep2')
        zero_proof = self._zero['proof']
        for field, actual in (('keytone_request_sha256', _digest(request)), ('keytone_sleep_call_sha256', _digest(sleep)),
            ('source_analog_history_sha256', _digest(self._source_analog)),
            ('programming_history_sha256', _digest(self._source_programming)),
            ('shutdown_history_sha256', _digest(shutdown)), ('stop_history_sha256', _digest(stop))):
            _guard(_sha(zero_proof.get(field)) and zero_proof[field] == actual,
                'the captured zero was detached from '+field)
        _guard(_matches(zero_proof, dict(cycle_serial=3, keytone_request_write_ordinal=request['write_ordinal']))
            and type(zero_proof.get('keytone_observed_write_count')) is int
            and zero_proof['keytone_observed_write_count'] == request['write_ordinal']
            and shutdown == self._source_shutdown and stop == self._source_stop and afe == self._source_afe,
            'zero-source immutable shutdown/stop/AFE histories or actual captured cursor changed')
        # These detached views compare the earlier actual output proof at its
        # recorded cursor. They never replace a live history or infer an age.
        zero_keytone = dict(keytone, observed_absolute_writes=zero_proof['keytone_observed_write_count'])
        zero_programming = dict(programming, observed_absolute_writes=zero_proof['keytone_observed_write_count'])
        _guard(zero_programming == self._source_programming
            and _digest((zero_keytone, zero_programming, shutdown, stop, afe)) == zero_proof.get('predecessor_history_sha256'),
            'the actual zero\'s request/programming/source histories changed before FF')
        VirtualKeytoneCycle._program_proof(self, programming, self._source_analog, stop)
        expected_analog = copy.deepcopy(self._source_analog) | dict(authored_configuration_word=0,
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0),
            mcu_keytone_cycle_outputs=1, captured_keytone_cycle_outputs=[copy.deepcopy(self._zero)])
        _guard(analog == expected_analog and _digest(analog) == _digest(expected_analog),
            'FF requires the exact append-only actual zero/current0 authority and old ledger')
        tick, kernel = self._clock(), self._u32(0x40005ED8)
        _guard(type(tick) is int and type(zero_proof.get('device_tick')) is int
            and tick > zero_proof['device_tick'] > sleep['device_tick']
            and type(zero_proof.get('kernel_clock')) is int and zero_proof['kernel_clock'] == sleep['kernel_clock']
            and kernel == (sleep['kernel_clock']+1) & 0xFFFFFFFF
            and self._u32(0x40006594) == 0x29798 and self._ordinary(MED_TCB+0x18, 1) == b'\x02'
            and self._u32(MED_TCB+0x74) == 1
            and (initial_order or self._u32(MED_TCB+0x7C)==2
                and self._u32(MED_TCB+0x80)==MED_TCB and self._u32(MED_TCB+0x84)==0x2F548),
            'actual first subsequent kernel epoch or still-pending MED timer2F548 changed before FF')
        if initial_order:self._initial_wait(elapsed=1)
        return dict(cycle_serial=3, keytone_request_sha256=_digest(request), keytone_sleep_call_sha256=_digest(sleep),
            keytone_request_write_ordinal=request['write_ordinal'], keytone_observed_write_count=keytone['observed_absolute_writes'],
            programming_history_sha256=_digest(programming), shutdown_history_sha256=_digest(shutdown),
            stop_history_sha256=_digest(stop), source_analog_history_sha256=_digest(analog),
            predecessor_history_sha256=_digest((self.zero_snapshot(), keytone, programming, shutdown, stop, afe)),
            zero_request_sha256=_digest(self._zero), known_gain_word=gain, device_tick=tick, kernel_clock=kernel), sources

    def _native_token(self, keytone, programming):
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(type(self.cycle_serial) is int and self.cycle_serial == 3
            and _matches(keytone, common | dict(cycle_serial=3, issued_idle_inputs=1,
                issued_start_replies=0, issued_test_inputs=1, recorded_native_requests=1, initial_authored_polls=1))
            and keytone.get('invalidating_native_write') is None
            and keytone.get('native_sleep_return') is None and keytone.get('start_reply') is None,
            'this actual third-keytone first wait must remain pending with its idle input alone spent')
        idle, pre, request, commit, poll, sleep = (keytone.get(k) for k in (
            'idle_input', 'native_request_pre', 'request', 'native_request_commit',
            'initial_authored_poll', 'native_sleep_call'))
        _guard(_matches(idle, dict(address=ADDRESS, width=2, value=0, pc=0x081880E6))
            and _matches(pre, dict(pc=REQUEST_PC))
            and _matches(request, dict(source='continuously-observed-keytone-cycle-store', cycle_serial=3,
                address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
            and isinstance(keytone.get('accepted_native_store'), dict)
            and keytone['accepted_native_store'] == request and _digest(keytone['accepted_native_store']) == _digest(request)
            and _matches(commit, dict(pc=REQUEST_COMMIT)) and _matches(poll, dict(pc=0x08188112, value=1))
            and _matches(sleep, dict(pc=SLEEP_CALL))
            and _sha(request.get('frame_sha256')) and _sha(request.get('predecessor_history_sha256'))
            and pre.get('predecessor_history_sha256') == request['predecessor_history_sha256']
            and all(record.get('frame_sha256') == request['frame_sha256'] for record in (pre, commit, sleep))
            and type(idle.get('write_baseline')) is int and type(pre.get('write_baseline')) is int
            and type(request.get('write_ordinal')) is int
            and request['write_ordinal'] == idle['write_baseline']+1
            and pre['write_baseline'] == idle['write_baseline']
            and type(keytone.get('observed_absolute_writes')) is int
            and keytone['observed_absolute_writes'] >= request['write_ordinal']
            and type(programming.get('observed_absolute_writes')) is int
            and programming['observed_absolute_writes'] == keytone['observed_absolute_writes'],
            'fresh actual pre/store/commit/authored1/Sleep2 or continuous request cursor is missing')
        stages = (idle, pre, request, commit, poll, sleep)
        _guard(all(type(record.get('device_tick')) is int and type(record.get('kernel_clock')) is int for record in stages)
            and [record['device_tick'] for record in stages] == sorted(record['device_tick'] for record in stages)
            and all(record['kernel_clock'] == sleep['kernel_clock'] for record in stages)
            and isinstance(sleep.get('registers'), (tuple, list)) and len(sleep['registers']) == 15
            and all(type(v) is int for v in sleep['registers'])
            and all(sleep['registers'][n] == v for n, v in ((0, 2), (4, 0x2BD), (5, 0),
                (6, 0x08247F90), (7, 0), (10, 0x274B0), (11, MED_TCB-8), (13, KEYTONE_SP)))
            and hashlib.sha256(self._ordinary(KEYTONE_SP, 0x60)).hexdigest() == request['frame_sha256'],
            'actual request/wait chronology, native Sleep2 arguments or retained MED frame changed')
        notification = programming.get('captured_notification')
        prefix = notification.get('proof') if isinstance(notification, dict) else None
        _guard(isinstance(prefix, dict) and type(prefix.get('native_prefix_final_write_count')) is int
            and idle['write_baseline'] >= prefix['native_prefix_final_write_count']+len(SETUP_WRITES),
            'this idle/request did not follow the actual fresh programming4 prefix and native setup')
        return request, sleep

    def _zero_proof(self, sp):
        expected = (0, PORT, 0, FRAME_SP, 0x45B24, 0x45B64, 0, 0, 0x13, 1,
            0x400054B0, 0x40007BD4, 0x080D9651, FRAME_SP, 0x080D9785, STORE_PC)
        _guard(type(sp) is int and sp == FRAME_SP
            and all(type(self._regs(n)) is int and self._regs(n) == value for n, value in enumerate(expected)),
            'actual third-keytone zero operands, queued writer or native caller changed')
        programming,stop=self._programming(),self._stop()
        descriptor=self._initial_descriptor(programming,stop)
        initial_order=descriptor is not None
        queue=(6,6,PORT,255,PORT,0,PORT,255,PORT,0) if initial_order else (
            5,5,PORT,0,PORT,255,PORT,0,PORT,255)
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',
                *queue)
            and self._ordinary(0x45BAC, 72) == struct.pack('<18I', 0x10, 0, 7, 7,
                *(0x08184AF9, 0x20040, 0x080D97F5, 0)*3, 0x08184AF9, 0x20040)
            and self._ordinary(FRAME_SP+0x10, 24) == struct.pack('<6I', PORT, 0, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP+0x44) == 0x40003255,
            'actual AM7/7, wrapped zero5/5 queue, flags or copied native manager frame changed')
        for address, size in (*CODE_WINDOWS, (0x080E94C8, 0x30), (0x081880E6, 0x56), (0x08101B04, 0x28)):
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                'native queued output/flag producer/request/wait/caller code changed')
        sources = dict(keytone=self._keytone(), programming=programming, shutdown=self._shutdown(),
            stop=stop, analog=self._analog(), afe=self._afe())
        keytone, programming, shutdown, stop, analog, afe = (sources[k] for k in
            ('keytone', 'programming', 'shutdown', 'stop', 'analog', 'afe'))
        request, sleep = self._native_token(keytone, programming)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(_matches(shutdown, common | dict(cycle_serial=3, known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C))
            and _matches(shutdown.get('nonzero_read'), dict(issued=True, completed=True))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True))
            and _matches(stop, common | dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
            and _matches(stop.get('invalidating_stop_write'), dict(
                address=descriptor['handle_address']+1 if initial_order else 0x12749,
                width=1, value=0, pc=0x080E8F50))
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
            'actual shutdown3, spent third-stop or original pending AFE source changed')
        # Reuse the exact aggregate proof validator without creating an input
        # owner, supplying a value or changing any live cursor/history.
        VirtualKeytoneCycle._program_proof(self, programming, analog, stop)
        ff = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
            source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        original=dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
            mcu_second_shutdown_low2_clears=1,mcu_second_keytone_zero_requests=1,
            mcu_second_keytone_ff_requests=1,mcu_shutdown_cycle_low2_clears=1)
        if initial_order:
            original.update(mcu_partial_low2_clears=1,mcu_second_queued_zero_requests=1,mcu_third_queued_ff_requests=1)
            _guard(not any(k in analog for k in ('mcu_pending_ff_restart_requests','captured_pending_ff_restart'))
                and all(_matches(analog.get(k),v) and set(analog[k])==set(v) for k,v in (
                    ('captured_partial_low2_clear',partial),
                    ('captured_second_queued_zero',dict(address=PORT,width=2,value=0,pc=STORE_PC)),
                    ('captured_third_queued_ff',ff))),
                'original-order output mixed or changed its retained initial cleanup records')
        else:
            original['mcu_pending_ff_restart_requests']=1
            _guard(_matches(analog.get('captured_pending_ff_restart'),ff)
                and set(analog['captured_pending_ff_restart'])==set(ff),
                'original pending-restart FF source changed')
        _guard(_matches(analog, common | original)
            and all(_matches(analog.get(k), expected) and set(analog[k]) == set(expected)
                for k, expected in (('captured_request', ff),
                    ('captured_second_shutdown_low2_clear', partial),
                    ('captured_second_keytone_zero', dict(address=PORT, width=2, value=0, pc=STORE_PC)),
                    ('captured_second_keytone_ff', ff)))
            and analog.get('captured_shutdown_cycle_low2') == [dict(cycle_serial=3, **partial)]
            and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
            and not any(k in analog for k in ('mcu_keytone_cycle_outputs', 'captured_keytone_cycle_outputs')),
            'original FF/FF/second1C/zero/FF/shutdown3 ledger or unknown upper11 changed')
        tick, kernel = self._clock(), self._u32(0x40005ED8)
        _guard(type(tick) is int and tick > sleep['device_tick'] and kernel == sleep['kernel_clock']
            and keytone['observed_absolute_writes'] == request['write_ordinal']
            and self._u32(0x40006594) == 0x29798 and self._ordinary(MED_TCB+0x18, 1) == b'\x02'
            and self._u32(MED_TCB+0x74) == 1
            and (initial_order or self._u32(MED_TCB+0x7C)==2
                and self._u32(MED_TCB+0x80)==MED_TCB and self._u32(MED_TCB+0x84)==0x2F548),
            'actual Sleep2 call has not remained in its first kernel epoch with the fresh MED timer2F548')
        if initial_order:self._initial_wait()
        return dict(cycle_serial=3, keytone_request_sha256=_digest(request),
            keytone_sleep_call_sha256=_digest(sleep), keytone_request_write_ordinal=request['write_ordinal'],
            keytone_observed_write_count=keytone['observed_absolute_writes'],
            programming_history_sha256=_digest(programming), shutdown_history_sha256=_digest(shutdown),
            stop_history_sha256=_digest(stop), source_analog_history_sha256=_digest(analog),
            predecessor_history_sha256=_digest((keytone, programming, shutdown, stop, afe)),
            device_tick=tick, kernel_clock=kernel), sources

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and (self._zero is not None or self._ff is not None):
            _guard(False, 'full-word power readback, readiness, stabilization and completion remain UNKNOWN')
        return None

    def _view(self, kind):
        request = self._zero if kind == 'zero' else self._ff
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256, cycle_serial=self.cycle_serial,
            classification='CONFIRMED native queued '+kind+' output only; physical power UNKNOWN',
            **{'mcu_'+kind+'_requests': int(request is not None)}, pending_power_request=request is not None,
            captured_request=copy.deepcopy(request), sequence_pending=False,
            representative=(0 if kind == 'zero' else 0x1F) if request is not None else None,
            known_mask=0x1F if request is not None else 0, unknown_mask=0xFFE0 if request is not None else 0xFFFF)

    def zero_snapshot(self):
        return self._view('zero')

    def ff_snapshot(self):
        return self._view('ff')

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256, cycle_serial=self.cycle_serial,
            classification='CPU OUTPUTS ONLY: one third-keytone queued zero then FF; no DSP or power input',
            phase='complete' if self._ff is not None else 'zero-captured' if self._zero is not None else 'unissued',
            completed=self._ff is not None, sequence_pending=False, zero=self.zero_snapshot(), ff=self.ff_snapshot(),
            source_analog_history_sha256=_digest(self._source_analog) if self._source_analog is not None else None,
            source_programming_history_sha256=_digest(self._source_programming) if self._source_programming is not None else None,
            invalidating_native_output=copy.deepcopy(self._invalid),
            physical_readback_samples_irqs_completion='UNKNOWN; no inputs or physical results supplied',
            future_cycles_requests_and_reconfiguration='unsupported; no missing native request/wait adoption')

    def trace_snapshot(self):
        return self.snapshot()
