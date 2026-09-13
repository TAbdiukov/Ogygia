"""Local full battery at the original ADC request/completion boundary.

The firmware's task 9 still averages samples, applies its own thresholds,
sends status to task 64 and draws both gauges. This explicitly substitutes
one analog channel; it does not implement the missing DSP/ADC controller.
"""
from collections import Counter, deque
from unicorn import UC_HOOK_CODE, UcError


class NativeBatteryAdc:
    REQUEST_OFFSET = 0x49DF8
    REQUEST_BYTES = bytes.fromhex('b0b583b0002102ab1970043b197000ab1970477805784488')
    CALLER_OFFSET = 0x49796
    CALLER_BYTES = bytes.fromhex('019800f02efb61e0')
    RETURN_OFFSET = 0x4979C
    COMPLETION_OFFSET = 0x49BE8
    COMPLETION_BYTES = bytes.fromhex(
        'f0b582b0061c68460d1c0c49141c1f1c0cc90cc06a4608210948dff764fe'
        '0198694605700198468001988780201cdff779fd02b0f0bc08bc1847')
    GAUGE_OFFSET = 0x55474
    GAUGE_BYTES = bytes.fromhex('90b52d49ca880332824201dd00210ce08a880332824201dd012106e04988')
    CALIBRATION_ADDRESS = 0x010002F0
    GUI_LEVEL_ADDRESS = 0x081391F2
    REQUESTS = {bytes.fromhex('080b0000'): (8, 0),
                bytes.fromhex('090b0008'): (9, 2048)}

    def __init__(self, machine):
        self.machine = machine
        self.enabled = machine.config.get('battery', {}).get('full', True)
        self.counts = Counter()
        self.recent = deque(maxlen=16)
        self.sample = None
        address = machine.code_base + self.REQUEST_OFFSET
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._request, begin=address, end=address)

    def _validate(self, address):
        m, cpu = self.machine, self.machine.cpu
        if address != m.code_base + self.REQUEST_OFFSET or not cpu.cpsr & 0x20:
            raise ValueError('not the Thumb ADC request entry')
        if cpu.reg(14) != ((m.code_base + self.RETURN_OFFSET) | 1):
            raise ValueError('unrecognized ADC request caller')
        for offset, expected in ((self.REQUEST_OFFSET, self.REQUEST_BYTES),
                                 (self.CALLER_OFFSET, self.CALLER_BYTES),
                                 (self.COMPLETION_OFFSET, self.COMPLETION_BYTES),
                                 (self.GAUGE_OFFSET, self.GAUGE_BYTES)):
            if m.read(m.code_base + offset, len(expected)) != expected:
                raise ValueError('ADC or battery instructions differ')
        info = m.callbacks._safe_context() if m.callbacks else None
        if not info or info['logical_id'] != 8:
            raise ValueError('not a safe native task 8 context')
        pointer = cpu.reg(0)
        ram = m.config['memory']
        if not ram['ram_base'] + 12 <= pointer <= ram['ram_base'] + ram['ram_size'] - 4:
            raise ValueError('ADC message outside native RAM')
        payload = m.read(pointer, 4)
        if payload not in self.REQUESTS:
            raise ValueError('not an evidenced battery channel 11 request')
        recipient, token = self.REQUESTS[payload]
        header = m.read(pointer - 12, 12)
        if (header[4] != recipient or header[5] != 8
                or header[8:12] != bytes.fromhex('04002f1a')):
            raise ValueError('battery payload and native message header disagree')
        raw = m.read(self.CALIBRATION_ADDRESS, 8)
        charged, full, middle, low = (int.from_bytes(raw[n:n + 2], 'little') for n in range(0, 8, 2))
        if not 0 < low < middle < full or not full + 3 <= charged <= 1023:
            raise ValueError('battery calibration outside the evidenced ADC range')
        return dict(pc=address, caller=cpu.reg(14), request_pointer=pointer,
                    recipient=recipient, token=token, channel=11,
                    adc_value=charged, full_gauge_threshold=full + 3)

    def _request(self, uc, address, size, user):
        if not self.enabled:
            return
        try:
            row = self._validate(address)
        except (ValueError, UcError) as error:
            self.counts['outside_policy'] += 1
            self.machine.trace('battery', 'adc_policy_not_applied', reason=str(error))
            return
        # Tail-call the original response allocator/send routine before the
        # request prologue. Its native return consumes the original LR. No
        # queue slots, GUI state, instruction bytes or stack data are patched.
        for index, value in enumerate((row['adc_value'], row['channel'], row['recipient'], row['token'])):
            self.machine.cpu.set_reg(index, value)
        self.machine.cpu.branch((self.machine.code_base + self.COMPLETION_OFFSET) | 1)
        self.sample = row['adc_value']
        self.counts['battery_samples'] += 1
        self.recent.append(row)
        self.machine.trace('battery', 'local_full_adc_sample', **row)

    def snapshot(self):
        level = None
        if self.machine.milestones.get('gui_loop'):
            level = int.from_bytes(self.machine.read(self.GUI_LEVEL_ADDRESS, 2), 'little')
        return dict(enabled=self.enabled, target_percent=100 if self.enabled else None,
                    adc_value=self.sample, native_gauge_level=level,
                    counts=dict(self.counts), recent=list(self.recent),
                    policy='Calibrated full battery ADC channel 11; native averaging and GUI status')

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
