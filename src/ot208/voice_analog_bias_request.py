"""Retain the observed headset microphone-bias MCU request, not its effects."""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_headset import VirtualHeadset, AUX_STATE, DEFERRED_ACTIVE


ADDRESS, STORE_PC = 0x8050010C, 0x08184634
CODE_START, CODE_SIZE = 0x08184620, 0x50
REFRESH_PC, REFRESH_ENTRY = 0x0818425E, 0x08183E09
REFRESH_WINDOWS = ((0x08183E08, 0x5AC), (0x080E965E, 0x1A), (0x080DD2E4, 0x38))
CLASSIFICATION = 'CONFIRMED MCU microphone-bias request only; physical bias and ADC measurements UNKNOWN'
_SNAPSHOT_FIELDS = dict(requested_connected='_requested_connected', virtual_connected='_virtual_connected',
    native_absent_baseline='_baseline', host_actions='_actions', events='_events',
    action_cursor='_action_cursor', irq_asserted='_irq_asserted',
    published_hardware_line='_published_line', last_device_tick='_last_device_tick')


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 voice analog bias request: ' + detail)


def _uint(value, maximum=0xFFFFFFFF):
    return type(value) is int and 0 <= value <= maximum


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class VoiceAnalogBiasRequest:
    def __init__(self, image, backing_dict, *, memory_read, registers,
                 headset_snapshot, device_clock, enabled=False):
        if type(image) is not bytes or len(image) != 0x400000 or sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Voice analog bias capture requires the verified external unlocked image')
        if type(enabled) is not bool or type(backing_dict) is not dict:
            raise ValueError('Voice analog bias capture requires boolean capability and shared backing')
        if any(not callable(c) for c in (memory_read, registers, headset_snapshot, device_clock)):
            raise ValueError('Voice analog bias capture requires native source callbacks')
        self._image, self._read, self._regs = image, memory_read, registers
        self._headset, self._clock = headset_snapshot, device_clock
        self.enabled, self.backing, self._requests = enabled, backing_dict, []

    def _valid_headset(self, source):
        """Validate a retained public view purely; never run or install an owner."""
        try:
            if type(source) is not dict or source.get('enabled') is not True:
                return False
            # Reuse the endpoint's complete history/schema validation. This
            # temporary checker is not a guest resource, and is never serviced.
            checker = VirtualHeadset(self._image, memory_read=self._read,
                eint_snapshot=lambda: None, native_irq_line=lambda _: None,
                set_irq_level=lambda *_: None, device_clock=self._clock, enabled=True)
            for key, field in _SNAPSHOT_FIELDS.items():
                setattr(checker, field, source[key])
            pending = source['pending_event_ordinal']
            if pending is not None and (not _uint(pending) or pending < 1):
                return False
            checker._pending_event = None if pending is None else pending - 1
            checker.validate_state()
            return checker.snapshot() == source
        except (KeyError, TypeError, ValueError, Trap):
            return False

    def _observed_headset_prefix(self, source, tick):
        if not self._valid_headset(source):
            return False
        if not (source['active'] is True and source['requested_connected'] is True
                and source['virtual_connected'] is True and source['pending_event_ordinal'] == 1
                and source['irq_asserted'] is False and source['published_hardware_line'] == 10
                and source['action_cursor'] == 1 and len(source['host_actions']) == len(source['events']) == 1
                and source['last_device_tick'] <= tick):
            return False
        event, baseline = source['events'][0], source['native_absent_baseline']
        qualifications, acknowledgements = event['qualifications'], event['acknowledgements']
        if not (event['connected'] is True and event['pending_status'] is False
                and event['native_completion'] is None and len(qualifications) == len(acknowledgements) == 2
                and [p['asserted'] for p in event['irq_levels']] == [True, False, True, False]
                and baseline['aux_state'] == 0 and baseline['configuration'] == 0x87FF
                and baseline['software_allow'] == 0 and baseline['software_delay'] == 50
                and qualifications[1]['kind'] == 'native-debounce-unmask'
                and qualifications[1]['pc'] == 0x08188526
                and qualifications[1]['source']['software_allow'] == 1
                and all(a['pc'] == 0x080DD1BA and a['source']['mask'] == 0x7F
                        and a['source']['aux_state'] == 0 and a['source']['configuration'] == 0x87FF
                        and a['source']['software_allow'] == 0 for a in acknowledgements)
                and acknowledgements[0]['source']['deferred_active'] == 0
                and acknowledgements[1]['source']['deferred_active'] == 1
                and event['latched_tick'] < acknowledgements[0]['device_tick']
                < qualifications[1]['device_tick'] < acknowledgements[1]['device_tick'] <= tick):
            return False
        return True

    def _retains_headset(self, retained):
        current = self._headset()
        if not self._valid_headset(current):
            return False
        if (current['native_absent_baseline'] != retained['native_absent_baseline']
                or current['host_actions'][:1] != retained['host_actions']
                or not current['events']):
            return False
        old, new = retained['events'][0], current['events'][0]
        return (all(new[k] == old[k] for k in ('ordinal', 'action_ordinal', 'connected',
                    'queued_tick', 'latched_tick', 'source'))
                and new['qualifications'][:2] == old['qualifications']
                and new['acknowledgements'][:2] == old['acknowledgements']
                and new['irq_levels'][:4] == old['irq_levels'])

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != ADDRESS:
            return False
        if not self._requests and type(value) is int and value == 0:
            return False  # Existing passive startup zeros remain with their owner.
        if self._requests:
            return self._capture_refresh(address, width, value, pc=pc, sp=sp)
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and width == 2 and value == 0x20 and pc == STORE_PC,
               'only the actual first H16 microphone-bias20 store is supported')
        registers = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in registers) and registers[15] == pc
               and registers[1] == registers[2] == 0x20 and registers[3] == ADDRESS
               and registers[4] == 1 and registers[5] == 0x45B24,
               'native read/OR20 destination or store operands changed')
        stack = registers[13]
        _guard(not stack & 3 and (0 < stack <= 0x100000 - 16 or 0x40000000 <= stack <= 0x4000A000 - 16)
               and (sp is None or type(sp) is int and sp == stack), 'native stack identity is invalid')
        prior = self.backing.get(ADDRESS)
        _guard(type(prior) is int and prior == 0, 'the actual previously authored analog control is not zero')
        code = self._image[CODE_START - 0x08000000:CODE_START - 0x08000000 + CODE_SIZE]
        _guard(self._read(CODE_START, CODE_SIZE) == code, 'native microphone-bias read/OR/store code changed')
        frame = self._read(stack, 16)
        expected = b''.join(v.to_bytes(4, 'little') for v in (0x1068C, AUX_STATE, 0x0823BF9E, 0x08185641))
        _guard(frame == expected and self._read(AUX_STATE, 2) == b'\0\1'
               and self._read(DEFERRED_ACTIVE, 4) == b'\1\0\0\0'
               and self._read(0x45B2D, 1) == b'\1',
               'the original AUX callback/accessory-flag frame is not active')
        tick = self._clock()
        _guard(_uint(tick, 0xFFFFFFFFFFFFFFFF), 'actual device clock is unavailable')
        source = self._headset()
        _guard(self._observed_headset_prefix(source, tick),
               'the actual first plug/two LISR ACKs/native debounce/HISR prefix is missing')
        record = dict(address=address, width=width, value=value, pc=pc, sp=stack,
            device_tick=tick, registers=registers, prior_authored_word=prior,
            native_code_sha256=sha256(code).hexdigest(), native_aux_frame=tuple(
                int.from_bytes(frame[n:n + 4], 'little') for n in range(0, 16, 4)),
            headset=deepcopy(source), headset_history_sha256=_digest(source))
        self.backing[ADDRESS] = value  # MCU request, not physical readback.
        self._requests.append(record)
        return True

    def _completed_headset(self, source):
        if not self._valid_headset(source) or not self._requests:
            return False
        first = self._requests[0]['headset']
        if (source['host_actions'][:1] != first['host_actions']
                or source['native_absent_baseline'] != first['native_absent_baseline']
                or len(source['events']) != 1 or len(source['host_actions']) != 1
                or source['pending_event_ordinal'] is not None):
            return False
        event, old = source['events'][0], first['events'][0]
        done = event['native_completion']
        return (all(event[k] == old[k] for k in ('ordinal', 'action_ordinal', 'connected',
                    'queued_tick', 'latched_tick', 'source'))
                and event['qualifications'] == old['qualifications']
                and event['acknowledgements'][:2] == old['acknowledgements']
                and len(event['acknowledgements']) == 3
                and event['acknowledgements'][2]['pc'] == 0x080DD31A
                and done is not None and done['source']['aux_state'] == 1
                and done['source']['software_delay'] == 100
                and done['source']['configuration'] & 0x800
                and done['source']['deferred_active'] == 0)

    def _capture_refresh(self, address, width, value, *, pc, sp):
        clearing = len(self._requests) == 2
        _guard(len(self._requests) == 1 or clearing and value == 0,
               'only the observed third bias-clear0 output is supported; later outputs remain unknown')
        try:
            self.validate_state()
        except ValueError:
            _guard(False, 'the original bias request lost its retained native source')
        expected = 0 if clearing else 0x20
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and width == 2 and value == expected and pc == REFRESH_PC,
               'only the observed next AFE event-handler H16 reassertion20 or owned clear0 is supported')
        registers = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in registers) and registers[15] == pc
               and registers[2] == 0x45B24 and registers[3] == 0x80500100
               and registers[4] == 0x45BA4 and registers[5] == expected,
               'native AFE event-handler destination or store operands changed')
        stack = registers[13]
        _guard(not stack & 3 and 0x40000000 <= stack <= 0x4000A000 - 0x38
               and (sp is None or type(sp) is int and sp == stack), 'native event-handler stack is invalid')
        _guard(type(self.backing.get(ADDRESS)) is int and self.backing[ADDRESS] == 0x20,
               'the original authored microphone-bias request is missing')
        hashes = []
        for a, n in REFRESH_WINDOWS:
            code = self._image[a - 0x08000000:a - 0x08000000 + n]
            _guard(self._read(a, n) == code, 'native AFE event/accessory selection code changed')
            hashes.append(sha256(code).hexdigest())
        raw = self._read(stack, 0x38)
        _guard(type(raw) is bytes and len(raw) == 0x38, 'the actual native callback frame is unavailable')
        frame = tuple(int.from_bytes(raw[n:n + 4], 'little') for n in range(0, 0x38, 4))
        index, table = frame[9], frame[10]
        _guard(_uint(index, 17) and 0 < table < table + 0xAC <= 0x100000 and not table & 3
               and frame[12] == 1 and frame[13] == 0x080E9673,
               'the original L1Audio callback-dispatch frame is not active')
        callback = int.from_bytes(self._read(table + 0x1C + index * 4, 4), 'little')
        argument = int.from_bytes(self._read(table + 0x64 + index * 4, 4), 'little')
        pending = int.from_bytes(self._read(table + 0x10, 4), 'little')
        _guard(callback == REFRESH_ENTRY and pending & (1 << index),
               'actual L1Audio callback registration/selected work bit changed')
        tcb = int.from_bytes(self._read(0x40006594, 4), 'little')
        _guard(0 < tcb < tcb + 0x34 <= 0x100000 and not tcb & 3,
               'current native task is outside ordinary TCB memory')
        task = self._read(tcb + 0x0C, 0x28)
        _guard(type(task) is bytes and len(task) == 0x28 and task[:12] == b'KSATL1AUDIO\0',
               'the actual callback is not running in the registered L1Audio task')
        base, size = int.from_bytes(task[0x18:0x1C], 'little'), int.from_bytes(task[0x24:0x28], 'little')
        _guard(0x40000000 <= base <= stack < stack + 0x38 <= base + size <= 0x4000A000
               and self._read(0x45B2D, 1) == bytes((0 if clearing else 1,))
               and self._read(AUX_STATE, 2) == b'\1\1'
               and self._read(DEFERRED_ACTIVE, 4) == bytes(4),
               'actual task stack, completed AUX source or accessory flag changed')
        tick, source = self._clock(), self._headset()
        _guard(_uint(tick, 0xFFFFFFFFFFFFFFFF) and tick > self._requests[-1]['device_tick']
               and self._completed_headset(source) and self._retains_headset(self._requests[0]['headset'])
               and source['last_device_tick'] <= tick,
               'the original bias source or actual completed headset prefix is missing')
        record = dict(kind='native-afe-bias-clear' if clearing else 'native-afe-bias-reassertion',
            address=address, width=width, value=value,
            pc=pc, sp=stack, device_tick=tick, registers=registers, prior_authored_word=0x20,
            parent_request_sha256=_digest(self._requests[-1]), native_code_sha256=hashes,
            native_event_frame=frame, native_event_source=dict(current_tcb=tcb,
                task_header=tuple(int.from_bytes(task[n:n + 4], 'little') for n in range(0, 12, 4)),
                stack_base=base, stack_size=size, event_table=table, event_index=index,
                pending_bits=pending, callback=callback, callback_argument=argument),
            headset=deepcopy(source), headset_history_sha256=_digest(source))
        if clearing:
            record['native_accessory_flag'] = 0
        self.backing[ADDRESS] = value
        self._requests.append(record)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if self.enabled and address == ADDRESS and self._requests:
            _guard(False, 'analog bias readback remains unknown after the request')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification=CLASSIFICATION, mcu_bias_requests=len(self._requests),
            pending_bias_request=bool(self._requests), captured_requests=deepcopy(self._requests),
            authored_analog_word=self._requests[-1]['value'] if self._requests else None,
            effects='no physical bias readback, ADC measurement, IRQ, audio or completion supplied')

    def validate_state(self, *, shared_control_owner=None):
        if (type(self._image) is not bytes or len(self._image) != 0x400000
                or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256
                or type(self.enabled) is not bool or type(self.backing) is not dict
                or type(self._requests) is not list or len(self._requests) > 3
                or not self.enabled and self._requests):
            raise ValueError('Invalid voice analog bias capability/history')
        foreign_control = False
        foreign_word = 0x24
        if self.backing.get(ADDRESS) == 0x24 and shared_control_owner is not None:
            from .voice_dac_route_requests import VoiceDACRouteRequests
            foreign = shared_control_owner
            if (type(foreign) is not VoiceDACRouteRequests or not foreign.enabled
                    or foreign.backing is not self.backing or foreign._route is None
                    or len(self._requests) not in (0, 3)):
                raise ValueError('Voice bias cannot borrow a foreign shared control without its owner')
            foreign.validate_state()
            if self._requests:
                last = self._requests[-1]
                tick = foreign._route['proof']['device_tick']
                if (type(last) is not dict or last.get('kind') != 'native-afe-bias-clear'
                        or type(last.get('value')) is not int or last['value'] != 0
                        or type(last.get('device_tick')) is not int
                        or type(tick) is not int or tick <= last['device_tick']):
                    raise ValueError('Foreign shared24 must follow the genuine completed bias-clear history')
            foreign_control = True
        elif self.backing.get(ADDRESS) == 0x25 and shared_control_owner is not None:
            from .opaque_vapdn_route_update import OpaqueVAPDNRouteUpdate
            foreign=shared_control_owner
            if (type(foreign) is not OpaqueVAPDNRouteUpdate or not foreign.enabled
                    or len(self._requests) not in (0,3)):
                raise ValueError('Voice bias cannot borrow an unowned queued VAPDN25')
            phone=getattr(foreign._authored,'__self__',None)
            if getattr(getattr(phone,'board',None),'config',None) is not self.backing:
                raise ValueError('Voice bias cannot borrow queued VAPDN25 from another control dictionary')
            receipt=foreign.validate_queued_output(current_word=(self.backing[ADDRESS],0x3F))
            if type(receipt) is not dict:
                raise ValueError('Voice bias requires the actual queued VAPDN25 receipt')
            if self._requests:
                last=self._requests[-1];tick=receipt['proof']['device_tick']
                if (type(last) is not dict or last.get('kind')!='native-afe-bias-clear'
                        or type(last.get('value')) is not int or last['value']!=0
                        or type(last.get('device_tick')) is not int
                        or type(tick) is not int or tick<=last['device_tick']):
                    raise ValueError('Queued VAPDN25 must follow the completed native bias-clear history')
            foreign_control=True
            foreign_word=0x25
        if not self._requests:
            if ADDRESS in self.backing and (type(self.backing[ADDRESS]) is not int or self.backing[ADDRESS] != 0):
                if foreign_control:
                    return
                from .voice_dac_route_requests import VoiceDACRouteRequests
                foreign = shared_control_owner
                if (type(self.backing[ADDRESS]) is not int or self.backing[ADDRESS] != 0x24
                        or type(foreign) is not VoiceDACRouteRequests or not foreign.enabled
                        or foreign.backing is not self.backing or foreign._route is None):
                    raise ValueError('Unissued voice analog bias owner cannot import an active control word')
                # A distinct native output owns24. It creates no Bias20 receipt.
                foreign.validate_state()
            return
        record = self._requests[0]
        keys = {'address', 'width', 'value', 'pc', 'sp', 'device_tick', 'registers',
                'prior_authored_word', 'native_code_sha256', 'native_aux_frame', 'headset', 'headset_history_sha256'}
        code = self._image[CODE_START - 0x08000000:CODE_START - 0x08000000 + CODE_SIZE]
        if (type(record) is not dict or set(record) != keys
                or any(type(record.get(k)) is not int or record[k] != v for k, v in
                    dict(address=ADDRESS, width=2, value=0x20, pc=STORE_PC, prior_authored_word=0).items())
                or not _uint(record.get('device_tick'), 0xFFFFFFFFFFFFFFFF)
                or type(record.get('registers')) is not tuple or len(record['registers']) != 16
                or not all(_uint(v) for v in record['registers'])
                or record['registers'][1:6] != (0x20, 0x20, ADDRESS, 1, 0x45B24)
                or record['registers'][15] != STORE_PC
                or type(record.get('sp')) is not int or record['sp'] != record['registers'][13]
                or record['sp'] & 3 or not (0 < record['sp'] <= 0x100000 - 16
                    or 0x40000000 <= record['sp'] <= 0x4000A000 - 16)
                or type(record.get('native_aux_frame')) is not tuple
                or record['native_aux_frame'] != (0x1068C, AUX_STATE, 0x0823BF9E, 0x08185641)
                or record.get('native_code_sha256') != sha256(code).hexdigest()
                or not self._observed_headset_prefix(record.get('headset'), record['device_tick'])
                or record.get('headset_history_sha256') != _digest(record['headset'])
                or not self._retains_headset(record['headset'])
                or type(self.backing.get(ADDRESS)) is not int
                or self.backing[ADDRESS] != (foreign_word if foreign_control else 0 if len(self._requests) == 3 else 0x20)):
            raise ValueError('Voice analog bias request lost its complete native bus/source history')
        if len(self._requests) >= 2:
            self._validate_refresh(self._requests[1])
        if len(self._requests) == 3:
            self._validate_refresh(self._requests[2], index=2)

    def _validate_refresh(self, record, *, index=1):
        keys = {'kind', 'address', 'width', 'value', 'pc', 'sp', 'device_tick', 'registers',
                'prior_authored_word', 'parent_request_sha256', 'native_code_sha256',
                'native_event_frame', 'native_event_source', 'headset', 'headset_history_sha256'}
        if index == 2:
            keys.add('native_accessory_flag')
        def valid(ok):
            if not ok:
                raise ValueError('Voice analog bias refresh lost its actual native parent/callback history')
        valid(type(record) is dict and set(record) == keys)
        expected = 0 if index == 2 else 0x20
        if index == 2:
            valid(type(record['native_accessory_flag']) is int and record['native_accessory_flag'] == 0)
        valid(record['kind'] == ('native-afe-bias-clear' if index == 2 else 'native-afe-bias-reassertion')
              and all(type(record[k]) is int and record[k] == v for k, v in
                dict(address=ADDRESS, width=2, value=expected, pc=REFRESH_PC, prior_authored_word=0x20).items())
              and _uint(record['device_tick'], 0xFFFFFFFFFFFFFFFF)
              and record['device_tick'] > self._requests[index - 1]['device_tick']
              and record['parent_request_sha256'] == _digest(self._requests[index - 1]))
        regs, frame, source = record['registers'], record['native_event_frame'], record['native_event_source']
        valid(type(regs) is tuple and len(regs) == 16 and all(_uint(v) for v in regs)
              and regs[2:6] == (0x45B24, 0x80500100, 0x45BA4, expected) and regs[15] == REFRESH_PC
              and type(record['sp']) is int and record['sp'] == regs[13] and not regs[13] & 3
              and type(frame) is tuple and len(frame) == 14 and all(_uint(v) for v in frame)
              and _uint(frame[9], 17) and frame[12:14] == (1, 0x080E9673)
              and type(source) is dict and set(source) == {'current_tcb', 'task_header', 'stack_base',
                'stack_size', 'event_table', 'event_index', 'pending_bits', 'callback', 'callback_argument'})
        valid(all(_uint(v) for k, v in source.items() if k != 'task_header')
              and type(source['task_header']) is tuple and source['task_header'] ==
                tuple(int.from_bytes(b'KSATL1AUDIO\0'[n:n + 4], 'little') for n in range(0, 12, 4))
              and 0 < source['current_tcb'] < source['current_tcb'] + 0x34 <= 0x100000
              and not source['current_tcb'] & 3
              and 0x40000000 <= source['stack_base'] <= regs[13] < regs[13] + 0x38
                <= source['stack_base'] + source['stack_size'] <= 0x4000A000
              and source['event_index'] == frame[9] and source['event_table'] == frame[10]
              and 0 < frame[10] < frame[10] + 0xAC <= 0x100000 and not frame[10] & 3
              and source['callback'] == REFRESH_ENTRY and source['pending_bits'] & (1 << frame[9]))
        hashes = [sha256(self._image[a - 0x08000000:a - 0x08000000 + n]).hexdigest() for a, n in REFRESH_WINDOWS]
        valid(type(record['native_code_sha256']) is list and record['native_code_sha256'] == hashes
              and self._completed_headset(record['headset'])
              and record['headset_history_sha256'] == _digest(record['headset'])
              and record['headset']['last_device_tick'] <= record['device_tick'])
        current = self._headset()
        old = record['headset']['events'][0]
        valid(self._valid_headset(current) and current['events']
              and current['events'][0]['native_completion'] == old['native_completion']
              and current['events'][0]['acknowledgements'][:3] == old['acknowledgements'])
