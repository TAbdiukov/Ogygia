"""Two actual CPU power stores during one newly recorded keytone wait.

The native queue baseline and timer link are observed per epoch. This owner
never supplies full-word readback, physical readiness or a start reply.
"""
from copy import deepcopy
import hashlib
import struct

from .keytone_power_output_cycle import KeytonePowerOutputCycle, _digest, _matches, PORT, STORE_PC, FRAME_SP
from .virtual_keytone_epoch import VirtualKeytoneEpoch
from .virtual_keytone_cycle import _sha
from .virtual_keytone_start import ADDRESS, REQUEST_PC, SLEEP_CALL, FRAME_SP as MED_SP, MED_TCB, SETUP_WRITES
from .analog_audio_power_request import CODE_WINDOWS, med_sleep_successor_inserted
from .variant import UNLOCKED_IMAGE_SHA256
from . import programming_epoch_request as native_request
from phoneemu.errors import Trap


# The SRAM frame ISR can publish these H16 words during the actual MED wait.
FRAME_ISR_STORES = ((0x58000040, 0x40002B80), (0x5000002A, 0x40002B98),
    (0x50000028, 0x40002BF8), (0x58000022, 0x40002BFC))


def _guard(condition, detail):
    if not condition: raise Trap('Unsupported OT208 fresh keytone power outputs: '+detail)


class KeytonePowerOutputEpoch(KeytonePowerOutputCycle):
    def __init__(self, firmware_data, *, cycle_serial, sherif_snapshot=None, **kwargs):
        if type(cycle_serial) is not int or cycle_serial < 4:
            raise ValueError('Fresh keytone power outputs require a new integer descriptor after retained cycle3')
        super().__init__(firmware_data, cycle_serial=3, **kwargs)
        self.cycle_serial = cycle_serial
        self._game_gain = None
        self._native_sherif = sherif_snapshot

    def _frame_isr_during_wait(self, ordinal, total):
        if total == ordinal:
            return True
        if total - ordinal != len(FRAME_ISR_STORES) or self._native_sherif is None:
            return False
        state = self._native_sherif()
        recent = [row for row in state['recent'] if row.get('operation') == 'write']
        expected = [dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC)]
        expected.extend(dict(operation='write', address=a, width=2, pc=pc) for a, pc in FRAME_ISR_STORES)
        return state['counts']['writes'] == total and recent[-len(expected):] == expected

    def _sources(self):
        return dict(keytone=self._keytone(), programming=self._programming(), shutdown=self._shutdown(),
            stop=self._stop(), analog=self._analog(), afe=self._afe())

    def _initial_descriptor(self, program, stop):
        if type(self) is not KeytonePowerOutputEpoch:
            return None
        serial = self.cycle_serial+1
        request = program.get('captured_native_request') if type(program) is dict else None
        proof = request.get(native_request.KEY) if type(request) is dict else None
        stopped = stop.get('request') if type(stop) is dict else None
        address = stopped.get('address') if type(stopped) is dict else None
        if proof is None:
            _guard(address is None or type(address) is int and address == 0x12749,
                'original-order output lost its owned programming request')
            return None
        native_request.validate_descriptor(self._image, stop, proof)
        _guard(type(program.get('cycle_serial')) is int and program['cycle_serial'] == serial
            and type(request.get('cycle_serial')) is int and request['cycle_serial'] == serial
            and proof['cycle_serial'] == serial
            and proof['source_history_sha256'] == request.get('predecessor_history_sha256')
            == program.get('predecessor_history_sha256'),
            'original-order output changed its actual programming source')
        return proof

    def _native_token(self, keytone, program):
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(_matches(keytone, common | dict(cycle_serial=self.cycle_serial, issued_idle_inputs=1,
            issued_start_replies=0, issued_test_inputs=1, recorded_native_requests=1, initial_authored_polls=1))
            and keytone.get('native_sleep_return') is None and keytone.get('start_reply') is None
            and keytone.get('invalidating_native_write') is None,
            'this fresh native request must remain in its actual first Sleep2 call with only idle0 spent')
        idle, pre, request, commit, poll, sleep = (keytone.get(k) for k in ('idle_input', 'native_request_pre',
            'request', 'native_request_commit', 'initial_authored_poll', 'native_sleep_call'))
        _guard(_matches(idle, dict(address=ADDRESS, width=2, value=0, pc=0x081880E6))
            and _matches(pre, dict(pc=REQUEST_PC))
            and _matches(request, dict(source='continuously-observed-keytone-cycle-store', cycle_serial=self.cycle_serial,
                address=ADDRESS, width=2, value=1, pc=REQUEST_PC))
            and keytone.get('accepted_native_store') == request
            and _matches(commit, dict(pc=0x0818810A)) and _matches(poll, dict(pc=0x08188112, value=1))
            and _matches(sleep, dict(pc=SLEEP_CALL))
            and _sha(request.get('frame_sha256')) and _sha(request.get('predecessor_history_sha256'))
            and all(row.get('frame_sha256') == request.get('frame_sha256') for row in (pre, commit, sleep))
            and pre.get('predecessor_history_sha256') == request.get('predecessor_history_sha256')
            and type(request.get('write_ordinal')) is int and type(idle.get('write_baseline')) is int
            and request['write_ordinal'] == idle['write_baseline']+1 and pre.get('write_baseline') == idle['write_baseline']
            and type(keytone.get('observed_absolute_writes')) is int
            and keytone['observed_absolute_writes'] >= request['write_ordinal']
            and program.get('observed_absolute_writes') == keytone['observed_absolute_writes'],
            'actual pre/store/commit/authored1/wait source or continuous accepted-write cursor is missing')
        stages = (idle, pre, request, commit, poll, sleep)
        _guard(all(type(row.get('device_tick')) is int and type(row.get('kernel_clock')) is int for row in stages)
            and [row['device_tick'] for row in stages] == sorted(row['device_tick'] for row in stages)
            and all(row['kernel_clock'] == sleep['kernel_clock'] for row in stages)
            and isinstance(sleep.get('registers'), (list, tuple)) and len(sleep['registers']) == 15
            and all(type(v) is int for v in sleep['registers'])
            and all(sleep['registers'][n] == v for n, v in ((0, 2), (4, 0x2BD), (5, 0), (6, 0x08247F90),
                (7, 0), (10, 0x274B0), (11, MED_TCB-8), (13, MED_SP)))
            and hashlib.sha256(self._ordinary(MED_SP, 0x60)).hexdigest() == request.get('frame_sha256'),
            'actual first-wait chronology, native Sleep2 arguments or saved request frame changed')
        notification = program.get('captured_notification')
        prefix = notification.get('proof') if isinstance(notification, dict) else None
        _guard(isinstance(prefix, dict) and type(prefix.get('native_prefix_final_write_count')) is int
            and idle['write_baseline'] >= prefix['native_prefix_final_write_count']+len(SETUP_WRITES),
            'request did not follow this actual fresh programming/setup prefix')
        return request, sleep

    def _context(self, kind, sp, sources):
        value = 0 if kind == 'zero' else 0xFF
        expected = (value, PORT, 0, FRAME_SP, 0x45B24, 0x45B64, 0, 0, 0x13, 1,
            0x400054B0, 0x40007BD4, 0x080D9651, FRAME_SP, 0x080D9785, STORE_PC)
        _guard(type(sp) is int and sp == FRAME_SP
            and all(type(self._regs(n)) is int and self._regs(n) == v for n, v in enumerate(expected)),
            'actual native queued power writer operands or copied caller changed')
        baseline = sources['programming'].get('native_queue_baseline')
        _guard(isinstance(baseline, dict) and isinstance(baseline.get('am_words'), list)
            and len(baseline['am_words']) == 20 and isinstance(baseline.get('register_queue_words'), list)
            and len(baseline['register_queue_words']) == 10, 'actual native queue baseline is absent')
        am, queue = list(baseline['am_words']), list(baseline['register_queue_words'])
        cursor = (baseline['am_cursor']+1)&0xFFFFFFFF
        am[0], am[2], am[3] = 0x10, cursor, cursor
        index = (baseline['queue_function']-0x45BAC)//4
        am[index:index+2] = [0x08184AF9, 0x20040]
        pending = queue[0]
        if kind == 'zero': queue[1] = pending
        else:
            queue[2+2*(pending&3):4+2*(pending&3)] = [PORT, 0xFF]
            queue[0] = queue[1] = (pending+1)&0xFFFFFFFF
        _guard(self._ordinary(0x45BAC, 80) == struct.pack('<20I', *am)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *queue)
            and self._ordinary(0x45B74, 8) == (bytes.fromhex('0001000000000000') if kind == 'zero' else bytes(8))
            and self._ordinary(FRAME_SP+0x10, 24) == struct.pack('<6I', PORT, value, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP+0x44) == 0x40003255,
            'actual wrapped native power dequeue, playback callback, flags or copied frame changed')
        for address, size in (*CODE_WINDOWS, (0x080E94C8, 0x30), (0x081880E6, 0x56),
            (0x08101B04, 0x28), (0x081840B6, 0x132), (0x081AD108, 0x10)):
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size], 'native output/gain/first-wait/caller code changed')
        timer = self._u32(MED_TCB+0x84)
        delta = self._u32(MED_TCB+0x7C)
        _guard(self._u32(0x40006594) == 0x29798 and self._ordinary(MED_TCB+0x18, 1) == b'\x02'
            and self._u32(MED_TCB+0x74) == 1 and delta <= 2
            and self._u32(MED_TCB+0x80) == MED_TCB and 0 < timer < 0x100000 and timer&3 == 0,
            'actual MED first Sleep2 timer is not active, self-linked, ordinary and aligned')
        if delta != 2:
            self._initial_wait(guard=_guard, elapsed=1 if kind == 'ff' else 0)
        return timer

    def _proof(self, kind, sp):
        sources = self._sources()
        keytone, program, shutdown, stop, analog, afe = (sources[k] for k in
            ('keytone', 'programming', 'shutdown', 'stop', 'analog', 'afe'))
        self._initial_descriptor(program, stop)
        request, sleep = self._native_token(keytone, program)
        timer = self._context(kind, sp, sources)
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        _guard(_matches(shutdown, common | dict(cycle_serial=self.cycle_serial, representative=0x1C,
            known_mask=0x1F, unknown_mask=0xFFE0))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True))
            and _matches(stop, common | dict(cycle_serial=self.cycle_serial, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True))
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
            'fresh completed stop/shutdown or original pending AFE source changed')
        tick, kernel = self._clock(), self._u32(0x40005ED8)
        _guard(type(tick) is int and tick > sleep['device_tick'], 'native output does not follow its actual first Sleep2 call')
        parents = (keytone, program, shutdown, stop, afe)
        proof = dict(cycle_serial=self.cycle_serial, keytone_request_sha256=_digest(request),
            keytone_sleep_call_sha256=_digest(sleep), keytone_request_write_ordinal=request['write_ordinal'],
            keytone_observed_write_count=keytone['observed_absolute_writes'], programming_history_sha256=_digest(program),
            shutdown_history_sha256=_digest(shutdown), stop_history_sha256=_digest(stop),
            source_analog_history_sha256=_digest(analog), native_timer_entry=timer, device_tick=tick, kernel_clock=kernel)
        from .game_midi_request import keytone_serials
        prior_count = 2*len(keytone_serials(analog, self.cycle_serial))
        if kind == 'zero':
            _guard(kernel == sleep['kernel_clock']
                and self._frame_isr_during_wait(request['write_ordinal'], keytone['observed_absolute_writes'])
                and _matches(analog, common | dict(authored_configuration_word=0x1C, mcu_keytone_cycle_outputs=prior_count,
                    mcu_shutdown_cycle_low2_clears=self.cycle_serial-2))
                and isinstance(analog.get('captured_keytone_cycle_outputs'), list)
                and len(analog['captured_keytone_cycle_outputs']) == prior_count
                and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)),
                'fresh zero requires actual source1C, intact prior power ledger and same initial wait epoch')
            VirtualKeytoneEpoch._program_proof(self, program, analog, stop)
        else:
            _guard(self._zero is not None and isinstance(self._zero.get('proof'), dict)
                and self._source_analog is not None and self._source_programming is not None
                and self._request_hash == _digest(request) and self._sleep_hash == _digest(sleep)
                and self._request_ordinal == request['write_ordinal'], 'FF lacks this actor\'s actual same-request zero')
            zero_proof = self._zero['proof']
            zero_keytone = dict(keytone, observed_absolute_writes=zero_proof['keytone_observed_write_count'])
            zero_program = dict(program, observed_absolute_writes=zero_proof['keytone_observed_write_count'])
            _guard(shutdown == self._source_shutdown and stop == self._source_stop and afe == self._source_afe
                and zero_proof.get('keytone_request_sha256') == _digest(request)
                and zero_proof.get('keytone_sleep_call_sha256') == _digest(sleep)
                and zero_proof.get('keytone_request_write_ordinal') == request['write_ordinal']
                and zero_proof.get('programming_history_sha256') == _digest(self._source_programming)
                and zero_proof.get('shutdown_history_sha256') == _digest(shutdown)
                and zero_proof.get('stop_history_sha256') == _digest(stop)
                and zero_program == self._source_programming
                and _digest((zero_keytone, zero_program, shutdown, stop, afe)) == zero_proof.get('predecessor_history_sha256')
                and zero_proof.get('source_analog_history_sha256') == _digest(self._source_analog)
                and kernel == (sleep['kernel_clock']+1)&0xFFFFFFFF
                and tick > zero_proof['device_tick'] > sleep['device_tick'],
                'preceding actual zero/source/cursor or chronology changed')
            zero_timer = zero_proof.get('native_timer_entry')
            if timer != zero_timer:
                _guard(med_sleep_successor_inserted(self._ordinary, self._u32, timer, zero_timer),
                    'first-wait timer link changed without a live application timer insertion')
                proof['native_timer_inserted_before'] = zero_timer
            expected = deepcopy(self._source_analog)
            rows = deepcopy(expected['captured_keytone_cycle_outputs'])+[deepcopy(self._zero)]
            expected.update(authored_configuration_word=0, mcu_keytone_cycle_outputs=prior_count+1,
                captured_keytone_cycle_outputs=rows,
                partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
            from .wt_cycle_object import catalog_asset
            gain = 0x77 if catalog_asset(self._image, stop) is not None else 0x44
            _guard(analog == expected and type(self._gain()) is int and self._gain() == gain,
                'FF requires the actual published zero and authored gain for this source')
            VirtualKeytoneEpoch._program_proof(self, program, self._source_analog, stop)
            proof.update(zero_request_sha256=_digest(self._zero), known_gain_word=gain)
            parents = (self.zero_snapshot(), *parents)
        proof['predecessor_history_sha256'] = _digest(parents)
        return proof, sources

    def _profile_power_reassert(self, address, width, value, pc, sp):
        """Accept the native profile-change queue's unchanged FF command."""
        if (address, width, value, pc, sp) != (PORT, 2, 0xFF, STORE_PC, FRAME_SP):
            return False
        packet = self._ordinary(0x28078, 16)
        if packet[:6] != bytes.fromhex('252441006c15') or packet[8:] != bytes(8):
            return False
        expected = (0xFF, PORT, 0, FRAME_SP, 0x45B24, 0x45B64, 0, 0, 0x13, 1,
            0x400054B0, 0x40007BD4, 0x080D9651, FRAME_SP, 0x080D9785, STORE_PC)
        analog = self._analog()
        ledger = analog.get('captured_keytone_cycle_outputs')
        queue = struct.unpack('<10I', self._ordinary(0x45B7C, 40))
        cursor = queue[0]
        slot = 2+2*((cursor-1)&3)
        _guard(self._invalid is None and type(ledger) is list and ledger and ledger[-1] == self._ff
            and analog.get('authored_configuration_word') == 0xFF
            and analog.get('partial_control_word') == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
            and self._clock() > self._ff['proof']['device_tick']
            and tuple(self._regs(n) for n in range(16)) == expected
            and cursor == queue[1] and cursor >= 2 and queue[slot:slot+2] == (PORT, 0xFF)
            and queue[2+2*((cursor-2)&3):4+2*((cursor-2)&3)] == (PORT, 0xFF)
            and self._ordinary(0x45B74, 8) == bytes(8)
            and self._ordinary(0x45BAC, 16)[:8] == struct.pack('<2I', 0x10, 0)
            and self._u32(0x45BB4) == self._u32(0x45BB8)
            and self._ordinary(FRAME_SP+0x10, 24) == struct.pack('<6I', PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP+0x44) == 0x40003255,
            'profile power reassert lost its same-value authority or consumed native queue entry')
        for start, end in ((0x080D8E8E, STORE_PC+2), (0x081841DE, 0x081841E8), (0x081B523A, 0x081B523E)):
            _guard(self._ordinary(start, end-start) == self._image[start-0x08000000:end-0x08000000],
                'profile power queue or dispatcher code changed')
        return True

    def write_idle_playback_gain(self, address, width, value, *, pc, sp):
        from . import game_midi_request as game
        if not self.enabled or address != 0x80500200 or pc != 0x081AD114 or value not in (0x44, 0x99):
            return False
        program = self._programming()
        source = game.idle_descriptor(program)
        if source is None:
            return False
        menu = source.get('menu') is True
        gain, previous_gain = (0x44, 0x99) if menu else (0x99, 0x44)
        start = self._keytone()
        _guard(type(width) is int and width == 2 and value == gain and sp == self._regs(13) == 0x4000795C
            and getattr(self, '_game_gain', None) is None and self._gain() == previous_gain
            and tuple(self._regs(n) for n in range(8)) == (4, gain & 15, gain, gain, 0x80500200, 0, 0, 0)
            and self._regs(14) == 0x081840D3
            and start.get('start_reply') is None and type(start.get('native_sleep_call')) is dict
            and self._clock() > start['native_sleep_call']['device_tick']
            and program.get('completed') is True,
            'gain after idle is not this actual first-wait native output')
        game.registered(self, source['player'], menu=menu)
        game.code(self, 0x081AD104, 0x12)
        machine = self._read.__self__
        machine.board.afe.backing[address] = value
        self._game_gain = dict(address=address, width=width, value=value, pc=pc,
            device_tick=self._clock(), start_request_sha256=_digest(start['request']))
        return True

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != PORT and pc != STORE_PC: return False
        keytone = self._keytone()
        if not isinstance(keytone, dict) or keytone.get('native_sleep_call') is None: return False
        from . import game_midi_request as game
        program = self._programming()
        source = game.idle_descriptor(program)
        if source is not None:
            menu = source.get('menu') is True
            request, sleep = self._native_token(keytone, program)
            analog = self._analog()
            gain = getattr(self, '_game_gain', None)
            power = self._read.__self__.analog_audio_power_request
            output_field = '_post_f1_keytone_ff' if menu else '_game_midi_power'
            zero_key = 'captured_game_exit_zero' if menu else 'captured_shutdown_zero'
            _guard((address, width, value, pc) == (PORT, 2, 0xFF, STORE_PC) and self._invalid is None
                and self._zero is None and self._ff is None and getattr(power, output_field, None) is None
                and isinstance(gain, dict) and gain['start_request_sha256'] == _digest(request)
                and sleep['device_tick'] < gain['device_tick'] < self._clock()
                and self._gain() == (0x44 if menu else 0x99) and self._u32(0x40005ED8) == (sleep['kernel_clock']+1)&0xFFFFFFFF
                and analog.get('authored_configuration_word') == 0
                and _digest(analog.get(zero_key)) == source['prior']['zero_sha256'],
                'power-on after idle lacks the earlier cleanup zero and the actual current gain output')
            self._context('ff', sp, self._sources())
            game.registered(self, source['player'], menu=menu)
            output = dict(address=address, width=width, value=value, pc=pc,
                device_tick=self._clock(), source_analog_sha256=_digest(analog), gain_sha256=_digest(gain),
                start_request_sha256=_digest(request), sleep_sha256=_digest(sleep))
            if menu:
                output['cycle_serial'] = self.cycle_serial
            setattr(power, output_field, output)
            power.backing[PORT] = value
            return True
        if self._ff is not None and self._profile_power_reassert(address, width, value, pc, sp):
            return True
        kind = 'zero' if self._zero is None else 'ff'
        _guard(self._invalid is None and self._ff is None and all(type(v) is int for v in (address, width, value, pc))
            and (address, width, value, pc) == (PORT, 2, 0 if kind == 'zero' else 0xFF, STORE_PC),
            'each epoch owns exactly two actual native H16 zero/FF outputs, in order')
        proof, sources = self._proof(kind, sp)
        request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        before = sources['analog']
        self._record(cycle_serial=self.cycle_serial, kind=kind, request=deepcopy(request))
        rows = deepcopy(before['captured_keytone_cycle_outputs'])+[deepcopy(request)]
        expected = deepcopy(before)
        expected.update(authored_configuration_word=value, mcu_keytone_cycle_outputs=len(rows), captured_keytone_cycle_outputs=rows,
            partial_control_word=dict(representative=value&0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(self._analog() == expected, 'native power publication changed older evidence or unknown upper11')
        if kind == 'zero':
            self._source_analog, self._source_programming = deepcopy(before), deepcopy(sources['programming'])
            self._source_shutdown, self._source_stop, self._source_afe = (deepcopy(sources[k]) for k in ('shutdown', 'stop', 'afe'))
            self._sleep_hash, self._request_hash, self._request_ordinal = (
                proof['keytone_sleep_call_sha256'], proof['keytone_request_sha256'], proof['keytone_request_write_ordinal'])
            self._zero = request
        else: self._ff = request
        return True

    def snapshot(self):
        state = super().snapshot()
        state['classification'] = 'CPU OUTPUTS ONLY: this fresh keytone epoch\'s actual queued zero then FF; no hardware input'
        return state
