"""One observed headset-route FF reassertion; no authority or DSP mutation."""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_audio_power_request import PORT, STORE_PC, FRAME_SP, CODE_WINDOWS
from .voice_analog_bias_request import VoiceAnalogBiasRequest, REFRESH_WINDOWS


CLASSIFICATION = 'CONFIRMED headset-route queued MCU FF output only; physical analog state UNKNOWN'
REG_QUEUE = (4, 4, PORT, 0xFF, PORT, 0, PORT, 0xFF, PORT, 0xFF)
FOLLOWUP_QUEUE = (5, 5, *REG_QUEUE[2:])
AM_QUEUE = (0x10, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040)
_MUTABLE_ANALOG = frozenset(('authored_configuration_word', 'partial_control_word'))


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 headset-route analog FF request: ' + detail)


def _uint(value, maximum=0xFFFFFFFF):
    return type(value) is int and 0 <= value <= maximum


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class HeadsetRouteAnalogFFRequest:
    def __init__(self, image, *, memory_read, registers, bias_snapshot,
                 headset_snapshot, analog_power_snapshot, device_clock, enabled=False):
        if type(image) is not bytes or len(image) != 0x400000 or sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Headset-route analog FF requires the verified external unlocked image')
        if type(enabled) is not bool or any(not callable(c) for c in
                (memory_read, registers, bias_snapshot, headset_snapshot, analog_power_snapshot, device_clock)):
            raise ValueError('Headset-route analog FF requires boolean capability and native sources')
        self._image, self._read, self._regs = image, memory_read, registers
        self._bias, self._headset, self._analog, self._clock = bias_snapshot, headset_snapshot, analog_power_snapshot, device_clock
        self.enabled, self._request = enabled, None
        self._followup_request = None

    def _ordinary(self, address, size):
        _guard(_uint(address) and type(size) is int and size > 0 and any(
            a <= address < address + size <= b for a, b in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof requires bounded ordinary RAM/ROM, never a functional MMIO sample')
        data = self._read(address, size)
        _guard(type(data) is bytes and len(data) == size, 'native proof bytes are incomplete')
        return data

    def _checker(self, headset):
        return VoiceAnalogBiasRequest(self._image, {0x8050010C: 0x20}, memory_read=self._read,
            registers=self._regs, headset_snapshot=lambda: headset, device_clock=self._clock, enabled=True)

    def _valid_sources(self, bias, headset):
        try:
            if (type(bias) is not dict or bias.get('enabled') is not True
                    or type(bias.get('mcu_bias_requests')) is not int or bias['mcu_bias_requests'] != 2
                    or type(bias.get('captured_requests')) is not list or len(bias['captured_requests']) != 2):
                return False
            checker = self._checker(headset)
            checker._requests = bias['captured_requests']
            checker.validate_state()  # Pure retained-data validation, never service/admission.
            second = bias['captured_requests'][1]
            return (checker.snapshot() == bias and checker._completed_headset(headset)
                    and second['native_event_frame'][6:8] == (PORT, 0xFF))
        except (KeyError, TypeError, ValueError, Trap):
            return False

    @staticmethod
    def _analog_source(source):
        partial = dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        output = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        clear = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                     source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        expected = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            mcu_power_requests=1, pending_analog_power_request=True, captured_request=output,
            authored_configuration_word=0xFF, documented_rw_control_mask=0x1F,
            mcu_partial_low2_clears=1, captured_partial_low2_clear=clear,
            mcu_second_queued_zero_requests=1, captured_second_queued_zero=dict(output, value=0),
            mcu_third_queued_ff_requests=1, captured_third_queued_ff=output,
            partial_control_word=partial, sequence_pending=False)
        return (type(source) is dict and all(type(source.get(k)) is type(v) and source[k] == v
                for k, v in expected.items())
                and not any(k in source for k in ('mcu_pending_ff_restart_requests',
                    'mcu_keytone_cycle_outputs', 'mcu_shutdown_cycle_low2_clears')))

    @staticmethod
    def _analog_retained(current, source):
        keys = source.keys() - _MUTABLE_ANALOG
        if (type(current) is not dict or not keys <= current.keys()
                or _digest({k: current[k] for k in keys}) != _digest({k: source[k] for k in keys})):
            return False
        partial = current.get('partial_control_word')
        return (type(partial) is dict and set(partial) == {'representative', 'known_mask', 'unknown_mask'}
                and _uint(partial['representative'], 0x1F)
                and type(partial['known_mask']) is int and partial['known_mask'] == 0x1F
                and type(partial['unknown_mask']) is int and partial['unknown_mask'] == 0xFFE0)

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != PORT and pc != STORE_PC:
            return False
        if self._request is not None:
            return self._capture_followup(address, width, value, pc=pc, sp=sp)
        bias = self._bias()
        if not (type(bias) is dict and type(bias.get('mcu_bias_requests')) is int and bias['mcu_bias_requests'] == 2):
            return False
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (PORT, 2, 0xFF, STORE_PC), 'only the actual next H16 FF store is supported')
        registers = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in registers) and registers[0:2] == (0xFF, PORT)
               and registers[3:8] == (FRAME_SP, 0x45B24, 0x45B64, 0, 0)
               and registers[13:16] == (FRAME_SP, 0x080D9785, STORE_PC)
               and (sp is None or type(sp) is int and sp == FRAME_SP),
               'native store operands/copied queue writer frame changed')
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
               and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *REG_QUEUE)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I', *AM_QUEUE),
               'actual queue4/4 retainedFF/0/FF/FF, flags or AM3/3 changed')
        frame = self._ordinary(FRAME_SP, 0x48)
        _guard(frame[0x10:0x28] == struct.pack('<6I', PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
               and frame[0x44:0x48] == (0x40003255).to_bytes(4, 'little'),
               'native copied queue item/manager return changed')
        tcb = int.from_bytes(self._ordinary(0x40006594, 4), 'little')
        _guard(0 < tcb < tcb + 0x18 <= 0x100000 and not tcb & 3,
               'current task pointer is outside ordinary TCB memory')
        task_header = self._ordinary(tcb + 0x0C, 12)
        _guard(task_header[:9] == b'KSATIDLE\0',
               'actual native queued writer is not in the registered IDLE context')
        code_hashes = []
        for a, n in (*CODE_WINDOWS, *REFRESH_WINDOWS):
            code = self._image[a - 0x08000000:a - 0x08000000 + n]
            _guard(self._ordinary(a, n) == code, 'native queued writer/AFE producer code changed')
            code_hashes.append(sha256(code).hexdigest())
        headset, analog, tick = self._headset(), self._analog(), self._clock()
        _guard(self._valid_sources(bias, headset) and self._analog_source(analog)
               and _uint(tick, 0xFFFFFFFFFFFFFFFF) and tick > bias['captured_requests'][1]['device_tick'],
               'actual Bias2/completed plug/previous authored FF and low5 knowledge are required')
        proof = dict(device_tick=tick, registers=registers, current_tcb=tcb,
            native_task_header=tuple(int.from_bytes(task_header[n:n + 4], 'little') for n in (0, 4, 8)),
            native_register_queue=REG_QUEUE, native_am_queue=AM_QUEUE,
            native_frame=tuple(int.from_bytes(frame[n:n + 4], 'little') for n in range(0, len(frame), 4)),
            native_code_sha256=code_hashes, bias=deepcopy(bias), headset=deepcopy(headset), analog=deepcopy(analog),
            predecessor_history_sha256=_digest((bias, headset, analog)),
            known_mask=0x1F, unknown_mask=0xFFE0)
        proof['native_context_sha256'] = _digest(tuple(proof[k] for k in ('device_tick', 'registers',
            'current_tcb', 'native_task_header', 'native_register_queue', 'native_am_queue',
            'native_frame', 'native_code_sha256')))
        # Same authored FF and low5 knowledge: the distinct receipt belongs
        # here, with no publication or mutation of the old analog authority.
        _guard(self._analog() == analog, 'recording a new request cannot alter the existing analog authority')
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def _valid_clear_prefix(self, bias, headset, *, live=False):
        """Validate owned Bias3 data without copying current mutable ADC state."""
        try:
            rows = bias['captured_requests']
            if (type(bias) is not dict or bias.get('enabled') is not True
                    or type(rows) is not list or len(rows) < 3
                    or bias.get('firmware_sha256') != UNLOCKED_IMAGE_SHA256
                    or type(bias.get('mcu_bias_requests')) is not int or bias['mcu_bias_requests'] != len(rows)
                    or _digest(rows[:2]) != _digest(self._request['proof']['bias']['captured_requests'])):
                return False
            checker = VoiceAnalogBiasRequest(self._image, {0x8050010C: 0}, memory_read=self._read,
                registers=self._regs, headset_snapshot=lambda: headset, device_clock=self._clock, enabled=True)
            checker._requests = rows[:3]
            checker.validate_state()  # Pure retained prefix; no owner is installed or serviced.
            return (not live or checker.snapshot() == bias and checker._completed_headset(headset))
        except (KeyError, TypeError, ValueError, Trap):
            return False

    def _capture_followup(self, address, width, value, *, pc, sp):
        bias = self._bias()
        _guard(self._followup_request is None and type(bias) is dict
               and type(bias.get('mcu_bias_requests')) is int and bias['mcu_bias_requests'] == 3,
               'the observed output is already captured; next FF requires the actual third bias-clear receipt')
        try:
            self.validate_state()
        except ValueError:
            _guard(False, 'the first queued FF lost its immutable native source')
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and (address, width, value, pc) == (PORT, 2, 0xFF, STORE_PC),
               'only the observed second native H16 FF output is supported')
        registers = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in registers) and registers[0:2] == (0xFF, PORT)
               and registers[3:8] == (FRAME_SP, 0x45B24, 0x45B64, 0, 0)
               and registers[13:16] == (FRAME_SP, 0x080D9785, STORE_PC)
               and (sp is None or type(sp) is int and sp == FRAME_SP),
               'second output lost its actual copied queue-writer operands/frame')
        _guard(self._ordinary(0x45B74, 8) == bytes(8)
               and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *FOLLOWUP_QUEUE)
               and self._ordinary(0x45BAC, 40) == struct.pack('<10I', *AM_QUEUE),
               'second output requires actual wrapped register queue5/5 and unchanged AM3/3')
        frame = self._ordinary(FRAME_SP, 0x48)
        _guard(frame[0x10:0x28] == struct.pack('<6I', PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785)
               and frame[0x44:0x48] == (0x40003255).to_bytes(4, 'little'),
               'second native copied item or outer queue-manager return changed')
        tcb = int.from_bytes(self._ordinary(0x40006594, 4), 'little')
        _guard(0 < tcb < tcb + 0x18 <= 0x100000 and not tcb & 3,
               'second output current task pointer is outside ordinary RAM')
        task_header = self._ordinary(tcb + 0x0C, 12)
        _guard(task_header[:8] == b'KSATMMI\0',
               'second output requires the observed native interrupted MMI context')
        code_hashes = []
        for a, n in (*CODE_WINDOWS, *REFRESH_WINDOWS):
            code = self._image[a - 0x08000000:a - 0x08000000 + n]
            _guard(self._ordinary(a, n) == code, 'native second queued writer/AFE producer code changed')
            code_hashes.append(sha256(code).hexdigest())
        headset, analog, tick = self._headset(), self._analog(), self._clock()
        first = self._request['proof']
        _guard(self._valid_clear_prefix(bias, headset, live=True)
               and _digest(headset) == _digest(first['headset'])
               and headset['requested_connected'] is True and headset['virtual_connected'] is True
               and self._analog_source(analog) and self._analog_retained(analog, first['analog'])
               and _uint(tick, 0xFFFFFFFFFFFFFFFF)
               and tick > bias['captured_requests'][2]['device_tick'] > first['device_tick'],
               'second output lacks Bias3/stable completed plug/current FF/retained low5 knowledge')
        proof = dict(device_tick=tick, registers=registers, current_tcb=tcb,
            native_task_header=tuple(int.from_bytes(task_header[n:n + 4], 'little') for n in (0, 4, 8)),
            native_register_queue=FOLLOWUP_QUEUE, native_am_queue=AM_QUEUE,
            native_frame=tuple(int.from_bytes(frame[n:n + 4], 'little') for n in range(0, len(frame), 4)),
            native_code_sha256=code_hashes, parent_request_sha256=_digest(self._request),
            bias_clear_sha256=_digest(bias['captured_requests'][2]),
            bias_prefix_sha256=_digest(bias['captured_requests'][:3]),
            headset_prefix_sha256=_digest(first['headset']), analog=deepcopy(analog),
            predecessor_history_sha256=_digest((self._request, bias['captured_requests'][:3], first['headset'], analog)),
            known_mask=0x1F, unknown_mask=0xFFE0)
        proof['native_context_sha256'] = _digest(tuple(proof[k] for k in ('device_tick', 'registers',
            'current_tcb', 'native_task_header', 'native_register_queue', 'native_am_queue',
            'native_frame', 'native_code_sha256')))
        _guard(self._analog() == analog, 'second receipt cannot mutate the existing analog authority')
        self._followup_request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if self._request is not None and address == PORT:
            _guard(False, 'physical full-word analog readback remains unknown')
        return None

    def snapshot(self):
        result = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification=CLASSIFICATION, mcu_ff_requests=int(self._request is not None),
            pending_power_request=self._request is not None, captured_request=deepcopy(self._request),
            authored_bus_word=0xFF if self._request else None,
            representative=0x1F if self._request else None, known_mask=0x1F if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,
            effects='receipt only; prior authority unchanged; no physical result, ADC, IRQ or DSP input')
        if self._followup_request is not None:
            result.update(mcu_followup_ff_requests=1, captured_followup_request=deepcopy(self._followup_request))
        return result

    def validate_state(self):
        def valid(ok):
            if not ok: raise ValueError('Invalid headset-route analog FF native source/history')
        valid(type(self.enabled) is bool and type(self._image) is bytes and len(self._image) == 0x400000
              and sha256(self._image).hexdigest() == UNLOCKED_IMAGE_SHA256)
        if self._request is None:
            valid(self._followup_request is None)
            return
        request = self._request
        valid(self.enabled and type(request) is dict and set(request) == {'address', 'width', 'value', 'pc', 'proof'}
              and all(type(request[k]) is int and request[k] == v for k, v in
                dict(address=PORT, width=2, value=0xFF, pc=STORE_PC).items()))
        p = request['proof']
        keys = {'device_tick', 'registers', 'current_tcb', 'native_task_header', 'native_register_queue', 'native_am_queue',
                'native_frame', 'native_code_sha256', 'bias', 'headset', 'analog',
                'predecessor_history_sha256', 'native_context_sha256', 'known_mask', 'unknown_mask'}
        valid(type(p) is dict and set(p) == keys and _uint(p['device_tick'], 0xFFFFFFFFFFFFFFFF))
        regs, frame = p['registers'], p['native_frame']
        valid(type(regs) is tuple and len(regs) == 16 and all(_uint(v) for v in regs)
              and regs[0:2] == (0xFF, PORT) and regs[3:8] == (FRAME_SP, 0x45B24, 0x45B64, 0, 0)
              and regs[13:16] == (FRAME_SP, 0x080D9785, STORE_PC)
              and type(frame) is tuple and len(frame) == 18 and all(_uint(v) for v in frame)
              and frame[4:10] == (PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785) and frame[17] == 0x40003255
              and _uint(p['current_tcb']) and 0 < p['current_tcb'] < p['current_tcb'] + 0x18 <= 0x100000
              and not p['current_tcb'] & 3
              and type(p['native_task_header']) is tuple and len(p['native_task_header']) == 3
              and all(_uint(v) for v in p['native_task_header'])
              and b''.join(v.to_bytes(4, 'little') for v in p['native_task_header'])[:9] == b'KSATIDLE\0'
              and type(p['native_register_queue']) is tuple and p['native_register_queue'] == REG_QUEUE
              and type(p['native_am_queue']) is tuple and p['native_am_queue'] == AM_QUEUE
              and type(p['known_mask']) is int and p['known_mask'] == 0x1F
              and type(p['unknown_mask']) is int and p['unknown_mask'] == 0xFFE0)
        hashes = [sha256(self._image[a - 0x08000000:a - 0x08000000 + n]).hexdigest()
                  for a, n in (*CODE_WINDOWS, *REFRESH_WINDOWS)]
        valid(type(p['native_code_sha256']) is list and p['native_code_sha256'] == hashes
              and p['native_context_sha256'] == _digest(tuple(p[k] for k in ('device_tick', 'registers',
                'current_tcb', 'native_task_header', 'native_register_queue', 'native_am_queue',
                'native_frame', 'native_code_sha256')))
              and self._valid_sources(p['bias'], p['headset']) and self._analog_source(p['analog'])
              and p['device_tick'] > p['bias']['captured_requests'][1]['device_tick']
              and p['predecessor_history_sha256'] == _digest((p['bias'], p['headset'], p['analog'])))
        bias, headset, analog = self._bias(), self._headset(), self._analog()
        old = p['headset']['events'][0]
        checker = self._checker(headset)
        valid(type(bias) is dict and bias.get('enabled') is True
              and bias.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
              and type(bias.get('captured_requests')) is list
              and _digest(bias['captured_requests'][:2]) == _digest(p['bias']['captured_requests'])
              and checker._valid_headset(headset) and headset['host_actions'][:1] == p['headset']['host_actions']
              and headset['native_absent_baseline'] == p['headset']['native_absent_baseline']
              and bool(headset['events']) and all(headset['events'][0][k] == old[k] for k in
                ('ordinal', 'action_ordinal', 'connected', 'queued_tick', 'latched_tick', 'source',
                 'qualifications', 'native_completion'))
              and headset['events'][0]['acknowledgements'][:3] == old['acknowledgements']
              and self._analog_retained(analog, p['analog']))
        if self._followup_request is not None:
            self._validate_followup()

    def _validate_followup(self):
        def valid(ok):
            if not ok: raise ValueError('Invalid second headset-route FF native source/history')
        request = self._followup_request
        valid(type(request) is dict and set(request) == {'address','width','value','pc','proof'}
              and all(type(request.get(k)) is int and request[k] == v for k,v in
                dict(address=PORT,width=2,value=0xFF,pc=STORE_PC).items()))
        p = request['proof']
        keys = {'device_tick','registers','current_tcb','native_task_header','native_register_queue',
                'native_am_queue','native_frame','native_code_sha256','parent_request_sha256',
                'bias_clear_sha256','bias_prefix_sha256','headset_prefix_sha256','analog',
                'predecessor_history_sha256','known_mask','unknown_mask','native_context_sha256'}
        valid(type(p) is dict and set(p) == keys and _uint(p['device_tick'], self._clock()))
        regs, frame = p['registers'], p['native_frame']
        valid(type(regs) is tuple and len(regs) == 16 and all(_uint(v) for v in regs)
              and regs[0:2] == (0xFF,PORT) and regs[3:8] == (FRAME_SP,0x45B24,0x45B64,0,0)
              and regs[13:16] == (FRAME_SP,0x080D9785,STORE_PC)
              and type(frame) is tuple and len(frame) == 18 and all(_uint(v) for v in frame)
              and frame[4:10] == (PORT,0xFF,0x45BAC,1,0x580002A4,0x080D9785) and frame[17] == 0x40003255
              and _uint(p['current_tcb']) and 0 < p['current_tcb'] < p['current_tcb']+0x18 <= 0x100000
              and not p['current_tcb'] & 3
              and type(p['native_task_header']) is tuple and len(p['native_task_header']) == 3
              and all(_uint(v) for v in p['native_task_header'])
              and b''.join(v.to_bytes(4,'little') for v in p['native_task_header'])[:8] == b'KSATMMI\0'
              and type(p['native_register_queue']) is tuple and p['native_register_queue'] == FOLLOWUP_QUEUE
              and type(p['native_am_queue']) is tuple and p['native_am_queue'] == AM_QUEUE
              and type(p['known_mask']) is int and p['known_mask'] == 0x1F
              and type(p['unknown_mask']) is int and p['unknown_mask'] == 0xFFE0)
        hashes = [sha256(self._image[a-0x08000000:a-0x08000000+n]).hexdigest()
                  for a,n in (*CODE_WINDOWS,*REFRESH_WINDOWS)]
        bias, headset, analog = self._bias(), self._request['proof']['headset'], self._analog()
        valid(self._valid_clear_prefix(bias,headset)
              and p['native_code_sha256'] == hashes and type(p['native_code_sha256']) is list
              and p['native_context_sha256'] == _digest(tuple(p[k] for k in ('device_tick','registers',
                'current_tcb','native_task_header','native_register_queue','native_am_queue',
                'native_frame','native_code_sha256')))
              and p['parent_request_sha256'] == _digest(self._request)
              and p['bias_clear_sha256'] == _digest(bias['captured_requests'][2])
              and p['bias_prefix_sha256'] == _digest(bias['captured_requests'][:3])
              and p['headset_prefix_sha256'] == _digest(headset)
              and p['device_tick'] > bias['captured_requests'][2]['device_tick'] > self._request['proof']['device_tick']
              and self._analog_source(p['analog']) and self._analog_retained(analog,p['analog'])
              and p['predecessor_history_sha256'] == _digest((self._request,bias['captured_requests'][:3],headset,p['analog'])))
