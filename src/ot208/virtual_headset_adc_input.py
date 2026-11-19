"""Virtual headset ADC samples through fresh verified native conversions."""
from copy import copy, deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


CON0, SAMPLE, REQUEST_PC, READ_PC = 0x80270000, 0x80270018, 0x08108B70, 0x08108C44
RAW_CODE = 400
WINDOWS = ((0x08108AA4, 0x80), (0x08108B20, 0x80), (0x08108C30, 0x48),
           (0x08108E64, 0xC0), (0x0810C390, 0x40), (0x0810C540, 0x28), (0x081B720C, 0xF8))
HISTORY, PREVIOUS = 'prior_conversions', 'preceding_conversion_sha256'
SELECTOR_TIMER_HELPERS = ((0x40001B50, 0x0827E0E0, 0x24), (0x40001B74, 0x0827E104, 0x64),
                          (0x40000E08, 0x0827D398, 0x1C))


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 headset ADC input: ' + detail)


def _uint(value, maximum=0xFFFFFFFF):
    return type(value) is int and 0 <= value <= maximum


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _same_selector(registers, previous):
    # R6 packs the timer snapshot in its upper half and the saved IRQ mask below.
    return (registers[:6] == previous[:6] and registers[7:] == previous[7:]
        and (registers[6] & 0xFFFF) == (previous[6] & 0xFFFF))


class VirtualHeadsetADCInput:
    def __init__(self, image, *, memory_read, registers, headset_snapshot,
                 bias_snapshot, route_ff_snapshot, device_clock, enabled=False):
        if type(image) is not bytes or len(image) != 0x400000 or sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Headset ADC requires the verified external unlocked image')
        if type(enabled) is not bool or any(not callable(c) for c in
                (memory_read, registers, headset_snapshot, bias_snapshot, route_ff_snapshot, device_clock)):
            raise ValueError('Headset ADC requires boolean input selection and actual native source callbacks')
        self._image, self._read, self._regs = image, memory_read, registers
        self._headset, self._bias, self._route, self._clock = headset_snapshot, bias_snapshot, route_ff_snapshot, device_clock
        self.enabled, self._request, self._publication, self._sample_reads = enabled, None, None, []

    def _ordinary(self, address, size):
        _guard(_uint(address) and type(size) is int and size > 0 and any(a <= address < address + size <= b
            for a, b in ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'source must be bounded ordinary RAM/ROM, not an ADC/MMIO response')
        data = self._read(address, size)
        _guard(type(data) is bytes and len(data) == size, 'native source bytes are incomplete')
        return data

    @staticmethod
    def _parents(headset, bias, route):
        try:
            event = headset['events'][0]
            return (type(headset) is dict and headset['enabled'] is True and headset['active'] is True
                and headset['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
                and headset['requested_connected'] is True and headset['virtual_connected'] is True
                and headset['pending_event_ordinal'] is None and len(headset['host_actions']) == len(headset['events']) == 1
                and headset['host_actions'][0]['connected'] is True and event['native_completion'] is not None
                and event['connected'] is True and len(event['acknowledgements']) == 3 and len(event['qualifications']) == 2
                and type(bias) is dict and bias['enabled'] is True and type(bias['mcu_bias_requests']) is int
                and bias['mcu_bias_requests'] == 2 and len(bias['captured_requests']) == 2
                and bias['captured_requests'][1]['kind'] == 'native-afe-bias-reassertion'
                and type(route) is dict and route['enabled'] is True and type(route['mcu_ff_requests']) is int
                and route['mcu_ff_requests'] == 1 and route['known_mask'] == 31 and route['unknown_mask'] == 0xFFE0
                and route['captured_request']['address'] == 0x80500208 and route['captured_request']['value'] == 255
                and route['captured_request']['pc'] == 0x080D8EAA
                and _digest(route['captured_request']['proof']['bias']['captured_requests']) == _digest(bias['captured_requests'])
                and route['captured_request']['proof']['headset']['events'][0]['native_completion'] == event['native_completion'])
        except (KeyError, IndexError, TypeError):
            return False

    def prepare_request(self, address, width, value, *, pc, previous_epoch):
        """Qualify known CPU output even in strict mode; never provide input."""
        prior = self._request
        if prior is not None:
            _guard(self.enabled and self._publication is not None and len(self._sample_reads) == 1,
                'the previous headset ADC conversion is already owned')
            _guard(type(previous_epoch) is int and previous_epoch >= prior['adc_epoch']
                and self._ordinary(0x10684, 4) == b'\x01\x01\0\x01',
                'a new headset conversion requires the native stable plugged state and a spent sample')
            self._validate_current()
        _guard(all(type(v) is int for v in (address, width, value, pc, previous_epoch))
               and (address, width, value, pc) == (CON0, 2, 4, REQUEST_PC) and previous_epoch >= 0,
               'only the actual fresh H16 channel2 selector request is supported')
        regs = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in regs) and regs[0:4] == (4, CON0, 4, 2) and regs[15] == pc,
               'native selector operands changed')
        pointer = regs[4]; index, remainder = divmod(pointer - 0x103AC, 24)
        _guard(remainder == 0 and 0 <= index < 18 and 0 < pointer < pointer + 24 <= 0x100000,
               'native object is outside its allocated descriptor table')
        descriptor = self._ordinary(pointer, 24)
        count = self._ordinary(0x102C6, 1)[0]
        _guard(index < count <= 18 and descriptor[0] == 0x2E
               and descriptor[4:8] == struct.pack('<I', 40) and descriptor[8:12] == bytes((2, index, 1, 1))
               and descriptor[12:16] == struct.pack('<I', 1)
               and descriptor[20:24] == struct.pack('<I', 0x08108E65),
               'actual AUX object/channel/period/evaluation/callback changed')
        if prior is None:
            _guard(self._ordinary(0x10684, 4) == b'\1\1\0\0', 'the native plug/classifier state is not active')
        else:
            _guard(pointer == prior['descriptor_address'] and _same_selector(regs, prior['registers'])
                and struct.unpack('<6I', descriptor) == prior['descriptor_words'],
                'stable headset conversion changed its native descriptor or selector frame')
            if regs[6] != prior['registers'][6]:
                _guard(all(self._ordinary(address, size) == self._image[rom-0x08000000:rom-0x08000000+size]
                    for address, rom, size in SELECTOR_TIMER_HELPERS), 'native selector timer helpers changed')
        hashes = []
        for a, n in WINDOWS:
            code = self._image[a - 0x08000000:a - 0x08000000 + n]
            _guard(self._ordinary(a, n) == code, 'native ADC request/getter/AUX classifier code changed')
            hashes.append(sha256(code).hexdigest())
        headset, bias, route, tick = self._headset(), self._bias(), self._route(), self._clock()
        if prior is not None:
            # Current ownership already checked the live append-only owners.
            # Join the stable plug to the original captured activation prefix.
            bias, route = prior['bias'], prior['route']
        _guard(self._parents(headset, bias, route) and _uint(tick, 0xFFFFFFFFFFFFFFFF)
               and tick > route['captured_request']['proof']['device_tick'], 'completed headset/Bias2/routeFF source is missing')
        prepared = dict(address=address, width=width, value=value, pc=pc, device_tick=tick,
            registers=regs, descriptor_address=pointer, descriptor_words=struct.unpack('<6I', descriptor),
            allocated_descriptor_count=count, previous_adc_epoch=previous_epoch, native_code_sha256=hashes,
            headset=deepcopy(headset), bias=deepcopy(bias), route=deepcopy(route),
            predecessor_history_sha256=_digest((headset, bias, route)))
        if prior is not None:
            _guard(tick > self._sample_reads[0]['device_tick'], 'headset conversion predates the prior native getter')
            prepared[PREVIOUS] = _digest(self._closed_conversion())
        return prepared

    def _closed_conversion(self):
        return dict(request={k: v for k, v in self._request.items() if k != HISTORY},
            publication=self._publication, sample_reads=self._sample_reads)

    @staticmethod
    def _timing(timing):
        if type(timing) is not dict:
            return False
        keys = ('epoch_instruction', 'last_instruction', 'instructions_per_qbit', 'phase_instructions',
                'counter', 'wrap', 'total_qbits', 'event0_count', 'event1_count', 'enabled')
        if not all(_uint(timing.get(k), 0xFFFFFFFFFFFFFFFF) for k in keys):
            return False
        rate = timing['instructions_per_qbit']; positions = timing.get('active_positions')
        return (rate > 0 and timing['wrap'] == 4999 and timing['counter'] == timing['total_qbits'] % 5000
            and timing['phase_instructions'] < rate
            and timing['last_instruction'] == timing['epoch_instruction'] + timing['total_qbits'] * rate + timing['phase_instructions']
            and type(positions) is dict and _uint(positions.get(0x80200404), 4999) and timing['enabled'] & 2)

    def accepted_request(self, prepared, *, request, timing, epoch):
        _guard(type(prepared) is dict and type(epoch) is int
               and epoch == prepared['previous_adc_epoch'] + 1 and self._timing(timing)
               and timing['last_instruction'] == prepared['device_tick']
               and type(request) is dict and all(request.get(k) == v for k, v in
                   dict(address=CON0, width=2, value=4, initial_value=4, pc=REQUEST_PC,
                        last_configuration_pc=REQUEST_PC, selected_channels=[2], trigger='TDMA_AUXEV1').items()),
               'accepted native selector lacks its own new epoch and exact fresh timing baseline')
        prior = self._request
        saved = deepcopy(prepared) | dict(adc_epoch=epoch, adc_request=deepcopy(request),
            timing=deepcopy(timing), observed_matching_event=None)
        if prior is not None:
            closed = self._closed_conversion()
            _guard(saved.get(PREVIOUS) == _digest(closed) and prior['adc_epoch'] < epoch
                and self._publication is not None and len(self._sample_reads) == 1,
                'the verified earlier headset result was replaced before retirement')
            saved[HISTORY] = [*prior.get(HISTORY, []), closed]
        else:
            _guard(PREVIOUS not in saved, 'first headset conversion acquired an earlier result')
        self._request, self._publication, self._sample_reads = saved, None, []

    def owns_request(self, epoch, request):
        return (self._request is not None and type(epoch) is int and epoch == self._request['adc_epoch']
                and type(request) is dict and _digest(request) == _digest(self._request['adc_request']))

    def publish(self, record, *, request, timing, epoch):
        _guard(self.owns_request(epoch, request) and timing == self._request['timing']
               and self._publication is None and self._request['observed_matching_event'] is None
               and type(record) is dict and record.get('kind') == 'auxadc_timing_request'
               and type(record.get('index')) is int and record['index'] == 1,
               'actual matching AUXEV1 does not belong to this fresh request')
        q, counter, instruction = (record.get(k) for k in ('total_qbits', 'counter', 'instruction'))
        t = self._request['timing']
        _guard(all(_uint(v, 0xFFFFFFFFFFFFFFFF) for v in (q, counter, instruction))
               and q > t['total_qbits'] and counter == q % 5000 == t['active_positions'][0x80200404]
               and instruction == t['epoch_instruction'] + q * t['instructions_per_qbit']
               and instruction > self._request['device_tick'] and instruction <= self._clock(),
               'publication requires a fresh actual native timing event, not elapsed host time')
        self._validate_current()
        bias, route = ((self._request['bias'], self._request['route']) if PREVIOUS in self._request
            else (self._bias(), self._route()))
        _guard(self._parents(self._headset(), bias, route),
               'the controlled plug/source changed before the requested conversion')
        self._request['observed_matching_event'] = deepcopy(record)
        _guard(self.enabled, 'request-only slice: actual AUXEV1 reached; raw400/status publication remains disabled')
        self._publication = dict(address=SAMPLE, width=2, channel=2, value=RAW_CODE,
            adc_epoch=epoch, device_tick=self._clock(), timing_event=deepcopy(record),
            request_sha256=self._request_digest(), getter_attempt=None,
            classification='DELIBERATE VIRTUAL raw400; not a physical voltage, calibration result or SAR timing')
        return RAW_CODE

    def _request_digest(self):
        return _digest({k:v for k,v in self._request.items() if k not in ('observed_matching_event', HISTORY)})

    def _completion_event(self):
        event = self._publication['timing_event']
        return dict(epoch_id=self._request['adc_epoch'],total_qbits=event['total_qbits'],
            counter=event['counter'],instruction=event['instruction'],channel_mask=4)

    def verify_publication(self, *, request, epoch, event, samples, retiring=False):
        self._validate_current()
        _guard(self.enabled and self.owns_request(epoch,request) and self._publication is not None
               and event == self._completion_event() and type(samples) is dict
               and set(samples) == {2} and type(samples[2]) is int and samples[2] == RAW_CODE
               and self._publication['getter_attempt'] is None,
               'no valid unaltered headset ADC publication belongs to this request')
        _guard(not retiring or len(self._sample_reads)==1,
               'a later conversion cannot discard an unread headset result')

    def observe_sample_read(self, address, width, *, pc, epoch):
        _guard(self.enabled and self._publication is not None and type(epoch) is int
               and epoch == self._request['adc_epoch'] and all(type(v) is int for v in (address,width,pc))
               and address == SAMPLE and width == 2 and not self._sample_reads
               and self._publication['getter_attempt'] is None, 'no fresh headset sample read is available')
        regs = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in regs) and pc == READ_PC and regs[15] == pc
               and regs[0] + 0x10 == SAMPLE and regs[1:4] == (0,4,CON0)
               and regs[4] == self._request['descriptor_address']
               and self._ordinary(READ_PC,2) == b'\x07\x8a',
               'actual LDRH R7,[R0,#10], source address or active descriptor changed')
        self.verify_publication(request=self._request['adc_request'],epoch=epoch,
            event=self._completion_event(),samples={2:RAW_CODE})
        tick=self._clock()
        _guard(_uint(tick,0xFFFFFFFFFFFFFFFF) and tick>=self._publication['device_tick'],
               'native sample read precedes its actual timing publication')
        self._sample_reads.append(dict(address=address,width=width,value=RAW_CODE,pc=pc,adc_epoch=epoch,
            device_tick=tick,registers=regs,publication_sha256=_digest(self._publication)))

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED native headset request; separately selected virtual ADC input',
            requested_virtual_raw_code=RAW_CODE, captured_request=deepcopy(self._request),
            publication=deepcopy(self._publication), sample_reads=deepcopy(self._sample_reads),
            input_policy='strict by default; selected raw400 per actual AUXEV1 and source-bound H16 getter; no physical SAR/IRQ')

    def validate_state(self):
        self._validate_current()
        if self._request is None or HISTORY not in self._request and PREVIOUS not in self._request:
            return
        history = self._request.get(HISTORY)
        if type(history) is not list or not history:
            raise ValueError('Retained headset ADC conversion history is missing')
        previous, last_request, last_read = None, None, -1
        for index, closed in enumerate([*history, self._closed_conversion()]):
            if (type(closed) is not dict or set(closed) != {'request', 'publication', 'sample_reads'}
                    or type(closed['request']) is not dict or HISTORY in closed['request']):
                raise ValueError('Malformed retained headset ADC conversion')
            checker = copy(self)
            checker._request, checker._publication, checker._sample_reads = (
                closed['request'], closed['publication'], closed['sample_reads'])
            checker._validate_current()
            r = checker._request
            if (r.get(PREVIOUS) != previous or r['device_tick'] <= last_read
                    or last_request is not None and (r['previous_adc_epoch'] < last_request['adc_epoch']
                        or not _same_selector(r['registers'], last_request['registers'])
                        or any(r[key] != last_request[key] for key in ('descriptor_address', 'descriptor_words')))):
                raise ValueError('Retained headset ADC conversion history was reordered')
            if index < len(history) and len(checker._sample_reads) != 1:
                raise ValueError('Retained headset ADC conversion lost its native getter')
            previous, last_request = _digest(closed), r
            last_read = checker._sample_reads[0]['device_tick'] if checker._sample_reads else -1

    def _validate_current(self):
        def valid(ok):
            if not ok: raise ValueError('Invalid native headset ADC request/input history')
        valid(type(self.enabled) is bool and type(self._sample_reads) is list and len(self._sample_reads)<=1)
        valid(type(self._image) is bytes and len(self._image) == 0x400000 and sha256(self._image).hexdigest() == UNLOCKED_IMAGE_SHA256)
        if self._request is None:
            valid(self._publication is None and not self._sample_reads)
            return
        r = self._request
        keys = {'address', 'width', 'value', 'pc', 'device_tick', 'registers', 'descriptor_address', 'descriptor_words',
                'allocated_descriptor_count', 'previous_adc_epoch', 'native_code_sha256', 'headset', 'bias', 'route', 'predecessor_history_sha256',
                'adc_epoch', 'adc_request', 'timing', 'observed_matching_event'}
        valid(type(r) is dict and set(r) - {HISTORY, PREVIOUS} == keys
            and (PREVIOUS not in r or type(r[PREVIOUS]) is str and len(r[PREVIOUS]) == 64)
            and all(type(r[k]) is int and r[k] == v for k, v in
              dict(address=CON0, width=2, value=4, pc=REQUEST_PC).items()) and _uint(r['device_tick'], 0xFFFFFFFFFFFFFFFF))
        valid(_uint(self._clock(), 0xFFFFFFFFFFFFFFFF) and self._clock() >= r['device_tick'])
        regs, words = r['registers'], r['descriptor_words']
        valid(type(regs) is tuple and len(regs) == 16 and all(_uint(v) for v in regs)
              and regs[0:4] == (4, CON0, 4, 2) and regs[15] == REQUEST_PC
              and type(r['descriptor_address']) is int and r['descriptor_address'] == regs[4]
              and type(words) is tuple and len(words) == 6 and all(_uint(v) for v in words))
        desc = struct.pack('<6I', *words); index, rem = divmod(r['descriptor_address'] - 0x103AC, 24)
        valid(rem == 0 and 0 <= index < 18 and desc[0] == 0x2E and words[1] == 40
              and desc[8:12] == bytes((2, index, 1, 1)) and words[3] == 1 and words[5] == 0x08108E65
              and type(r['allocated_descriptor_count']) is int and index < r['allocated_descriptor_count'] <= 18
              and type(r['previous_adc_epoch']) is int and r['previous_adc_epoch'] >= 0
              and type(r['adc_epoch']) is int and r['adc_epoch'] == r['previous_adc_epoch'] + 1
              and self._timing(r['timing']) and r['timing']['last_instruction'] == r['device_tick']
              and self.owns_request(r['adc_epoch'], r['adc_request'])
              and all(type(r['adc_request'].get(k)) is type(v) and r['adc_request'][k] == v for k,v in
                dict(address=CON0,width=2,value=4,initial_value=4,pc=REQUEST_PC,
                     last_configuration_pc=REQUEST_PC,selected_channels=[2],trigger='TDMA_AUXEV1').items())
              and self._parents(r['headset'], r['bias'], r['route'])
              and r['predecessor_history_sha256'] == _digest((r['headset'], r['bias'], r['route']))
              and r['native_code_sha256'] == [sha256(self._image[a-0x08000000:a-0x08000000+n]).hexdigest() for a,n in WINDOWS])
        headset, bias, route = self._headset(), self._bias(), self._route()
        try:
            old = r['headset']['events'][0]; new = headset['events'][0]
            valid(type(bias) is dict and type(route) is dict
                  and _digest(bias['captured_requests'][:2]) == _digest(r['bias']['captured_requests'])
                  and _digest(route['captured_request']) == _digest(r['route']['captured_request'])
                  and headset['host_actions'][:1] == r['headset']['host_actions']
                  and headset['native_absent_baseline'] == r['headset']['native_absent_baseline']
                  and all(new[k] == old[k] for k in ('source','qualifications','native_completion'))
                  and new['acknowledgements'][:3] == old['acknowledgements'])
        except (KeyError, TypeError, IndexError):
            valid(False)
        if self._publication is not None:
            p = self._publication; event = r['observed_matching_event']; t = r['timing']
            valid(self.enabled and type(p) is dict and set(p)=={'address','width','channel','value','adc_epoch',
                'device_tick','timing_event','request_sha256','getter_attempt','classification'}
                and all(type(p[k]) is int and p[k]==v for k,v in
                    dict(address=SAMPLE,width=2,channel=2,value=RAW_CODE,adc_epoch=r['adc_epoch']).items())
                and p['request_sha256']==self._request_digest() and type(event) is dict and p['timing_event']==event
                and event.get('kind')=='auxadc_timing_request' and type(event.get('index')) is int and event['index']==1
                and all(_uint(event.get(k),0xFFFFFFFFFFFFFFFF) for k in ('total_qbits','counter','instruction'))
                and event['total_qbits']>t['total_qbits']
                and event['counter']==event['total_qbits']%5000==t['active_positions'][0x80200404]
                and event['instruction']==t['epoch_instruction']+event['total_qbits']*t['instructions_per_qbit']
                and _uint(p['device_tick'],0xFFFFFFFFFFFFFFFF)
                and r['device_tick']<event['instruction']<=p['device_tick']<=self._clock()
                and p['classification']=='DELIBERATE VIRTUAL raw400; not a physical voltage, calibration result or SAR timing')
            attempt=p['getter_attempt']
            if attempt is not None:
                valid(type(attempt) is dict and set(attempt)=={'address','width','pc','adc_epoch','device_tick','registers'}
                    and attempt['address']==SAMPLE and attempt['width']==2 and attempt['adc_epoch']==r['adc_epoch']
                    and _uint(attempt['pc']) and _uint(attempt['device_tick'],self._clock())
                    and attempt['device_tick']>=p['device_tick']
                    and type(attempt['registers']) is tuple and len(attempt['registers'])==16
                    and all(_uint(v) for v in attempt['registers']) and attempt['registers'][15]==attempt['pc'])
            if self._sample_reads:
                read=self._sample_reads[0]
                valid(p['getter_attempt'] is None and type(read) is dict and set(read)=={'address','width','value',
                    'pc','adc_epoch','device_tick','registers','publication_sha256'}
                    and all(type(read[k]) is int and read[k]==v for k,v in
                        dict(address=SAMPLE,width=2,value=RAW_CODE,pc=READ_PC,adc_epoch=r['adc_epoch']).items())
                    and _uint(read['device_tick'],self._clock()) and read['device_tick']>=p['device_tick']
                    and type(read['registers']) is tuple and len(read['registers'])==16
                    and all(_uint(v) for v in read['registers']) and read['registers'][15]==READ_PC
                    and read['registers'][0]+0x10==SAMPLE and read['registers'][1:4]==(0,4,CON0)
                    and read['registers'][4]==r['descriptor_address']
                    and read['publication_sha256']==_digest(p))
        else:
            valid(not self._sample_reads)

    def validate_adc_owner(self, adc):
        self.validate_state()
        if getattr(adc, '_headset_inputs', None) is not self:
            raise ValueError('Headset ADC lost its actual host conversion-owner binding')
        if self._request is None:
            if adc._request is not None and adc._request.get('value', 0) & 4 or 2 in adc._samples:
                raise ValueError('Headset ADC selection/sample has no captured native request')
            return
        current=adc._request
        later_native=(type(current) is dict and type(current.get('value')) is int and current['value']>0
            and not current['value']&~0x41 and type(current.get('initial_value')) is int
            and current['initial_value']>0 and current['initial_value']&current['value']==current['initial_value']
            and all(type(current.get(k)) is int and current[k]==v for k,v in dict(address=CON0,width=2).items())
            and type(current.get('selected_channels')) is list
            and all(type(c) is int for c in current['selected_channels'])
            and current['selected_channels']==[c for c in (0,6)if current['value']&(1<<c)]
            and _uint(current.get('pc')) and _uint(current.get('last_configuration_pc'))
            and current.get('trigger')=='TDMA_AUXEV1' and len(self._sample_reads)==1
            and self._timing(adc._request_timing)
            and adc._request_timing['last_instruction']>self._sample_reads[0]['device_tick']
            and type(adc._virtual_complete) is bool and type(adc.backing.get(CON0)) is int
            and adc.backing[CON0]==(0 if adc._virtual_complete else current['value'])
            if self._publication is not None else False)
        if (self._publication is not None and len(self._sample_reads)==1
                and type(adc._epoch_id) is int and adc._epoch_id>self._request['adc_epoch']
                and later_native and type(adc.virtual_counts.get('request_epochs')) is int
                and adc.virtual_counts['request_epochs']==adc._epoch_id and 2 not in adc._samples):
            return  # A later independently verified0/6 conversion retains the spent headset history.
        if not self.owns_request(adc._epoch_id,adc._request) or adc._request_timing!=self._request['timing']:
            raise ValueError('Headset ADC token differs from its actual conversion owner')
        if self._publication is None and (adc._virtual_complete or adc._samples
                or self._request['observed_matching_event'] is not None):
            raise ValueError('Headset ADC request-only state lost its exact pending owner or hit a diagnostic event')
        if self._publication is not None and (not adc._virtual_complete or adc.backing.get(CON0)!=0
                or adc._samples!={2:RAW_CODE} or adc._completion_event!=self._completion_event()
                or self._publication['getter_attempt'] is not None):
            raise ValueError('Headset ADC publication lacks its actual complete owner or hit a getter diagnostic')
