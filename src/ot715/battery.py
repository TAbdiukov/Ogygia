"""Explicit connected/full virtual battery at original reporting boundaries.

The original store/return and UI rendering execute. Factory validity, analog
cache, charge/RF state and ADC acquisition/completion remain native.
"""
from phoneemu.errors import Trap


POLICY = 'connected-full-native-report-v3'


class VirtualBattery:
    STORE_PC, CALLER = 0x03C077B8, 0x03D42C01
    PRESENCE_PC, PRESENCE_CALLER = 0x03C077B0, 0x03D42B91
    FAULT_PRODUCER, EVENT_STORE, EVENT_CONSUMER = 0x03C07E10, 0x03C06F42, 0x03D42858
    CALIBRATION_FAULT, CONNECTED_REPORT = 5517, 5505
    EMITTER_ENABLE = 0x0307FFB5
    ANALOG_STATE = 0x0307FF9B
    CACHE, STATE, VALIDITY = 0x0307FF9F, 0x0307FF9E, 0x030808E7
    COMPONENT_VTABLE, COMPONENT_TYPE, REPORT_STATE = 0x03D4F86C, 6, 2
    CODE_RANGES = ((0x03C0779A, 0x03C077C4), (0x03C0788C, 0x03C07890),
                   (0x03C078A4, 0x03C078A8),
                   (0x03C0793C, 0x03C07940),
                   (0x03D0D400, 0x03D0D4A6), (0x03D0D53C, 0x03D0D548),
                   (0x03D42490, 0x03D424C2), (0x03D42540, 0x03D4256C),
                   (0x03D42888, 0x03D4288C),
                   (0x03D42A20, 0x03D42C52), (0x03D42C58, 0x03D42C68),
                   (0x03D42600, 0x03D42680),
                   (0x03C06F1C, 0x03C06F50), (0x03C07024, 0x03C07028),
                   (0x03C0704C, 0x03C07050), (0x03C0706C, 0x03C07070),
                   (0x03C07D88, 0x03C07E3A), (0x03C07EA0, 0x03C07ED4),
                   (0x03C0897C, 0x03C08A54), (0x03C1C3BA, 0x03C1C3D4),
                   (0x03D42850, 0x03D42974))

    def __init__(self, machine):
        self.machine = machine
        self.policy = POLICY
        self.reports = 0
        self.last_output = None
        self.presence_reports = 0
        self.last_presence_output = None
        self.calibration_fault_reports = 0
        self._fault_producer = None
        self._fault_messages = {}
        self.code = self._original_code()
        self.validate()
        self.hook = machine._code_hook(self.report, self.STORE_PC)
        self.hooks = [self.hook, machine._code_hook(self.presence, self.PRESENCE_PC),
                      machine._code_hook(self.fault_producer, self.FAULT_PRODUCER),
                      machine._code_hook(self.event_store, self.EVENT_STORE),
                      machine._code_hook(self.event_consumer, self.EVENT_CONSUMER)]

    def _original_code(self):
        fallback = self.machine.factory_fallback
        if fallback is None or not fallback.active:
            raise Trap('OT715 virtual battery requires the active factory profile')
        return [(start, fallback._original(start, end - start))
                for start, end in self.CODE_RANGES]

    def validate(self, *, initialized=False):
        from .factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_ID_SAMPLE
        machine, fallback = self.machine, self.machine.factory_fallback
        if (self.policy != POLICY or fallback is None or not fallback.active
                or type(self.reports) is not int or self.reports < 0
                or type(self.presence_reports) is not int or self.presence_reports < 0
                or type(self.calibration_fault_reports) is not int or self.calibration_fault_reports < 0
                or self.code != self._original_code()):
            raise Trap('OT715 virtual battery policy or original provenance changed')
        for address, expected in self.code:
            if machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 virtual battery original code changed at {address:#010x}')
        endpoint = machine.serial.endpoint
        expected_samples = {0: ANALOG_BATTERY_SAMPLE, 2: ANALOG_ID_SAMPLE, 6: 1023}
        if getattr(getattr(machine, 'profile', None), 'serial_cable', False):
            # The separate optional cable detector owns ADC7. Its presence
            # does not change the battery or ID inputs or permit other pins.
            expected_samples[7] = 1023
        if ANALOG_BATTERY_SAMPLE != 800 or endpoint.adc_samples != expected_samples:
            raise Trap('OT715 virtual battery requires its full virtual ADC input policy')
        # A restored conversion must keep its captured sample and deadline;
        # never resample or restart it when installing a reporting provider.
        if endpoint.adc_channel == 0 and endpoint.adc_sample != ANALOG_BATTERY_SAMPLE:
            raise Trap('OT715 virtual battery saved ADC sample differs from its input policy')
        if initialized and not fallback.analog_ready:
            raise Trap('OT715 virtual battery requires original analog initialization')
        for pointer, low, high in ((self.last_output, 0x0300000C, 0x031FFFF4),
                                   (self.last_presence_output, 0x03000004, 0x031FFFE0)):
            if pointer is not None and (type(pointer) is not int or pointer & 3
                                        or not low <= pointer <= high):
                raise Trap('OT715 virtual battery saved reporting pointer is invalid')
        if (self._fault_producer is not None and
                (type(self._fault_producer) is not dict or set(self._fault_producer) != {'source', 'stack'}
                 or type(self._fault_producer['source']) is not int
                 or self._fault_producer['source'] != 0x51
                 or type(self._fault_producer['stack']) is not int
                 or self._fault_producer['stack'] & 3
                 or not 0x03000010 <= self._fault_producer['stack'] <= 0x031FFFDC)):
            raise Trap('OT715 virtual battery pending fault producer is invalid')
        if type(self._fault_messages) is not dict:
            raise Trap('OT715 virtual battery pending fault messages are invalid')
        for pointer, source in self._fault_messages.items():
            if (type(pointer) is not int or pointer & 3 or not 0x03000000 <= pointer <= 0x031FFFF0
                    or type(source) is not int or source != 0x51):
                raise Trap('OT715 virtual battery pending fault message is invalid')

    def fault_producer(self, uc, address, size, data):
        """Record only the native missing-factory-calibration error, not other faults.

        C089D2 rejects validity0 and C08A2E calls C07D88(1). That routine
        remains active: state9, shutdown/error bookkeeping and its queued5517
        all execute. The explicitly virtual battery may report itself connected
        independently of this absent board calibration to its typed service.
        """
        machine, cpu = self.machine, self.machine.cpu
        if cpu.reg(4) != 1:
            return
        stack = cpu.reg(13)
        if stack & 3 or not 0x03000010 <= stack <= 0x031FFFDC:
            return
        if machine.u32(stack + 28) != 0x03C08A33:
            return
        self.validate()
        # Original C06F24..28 returns without allocating or publishing unless
        # this byte is one. Do not retain ownership of a nonexistent packet.
        if machine.read(self.EMITTER_ENABLE, 1) != b'\1':
            return
        source = int.from_bytes(machine.read(0x0307FF76, 2), 'little')
        if (address != self.FAULT_PRODUCER or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(0) != self.CALIBRATION_FAULT or cpu.reg(1) != source
                or source != 0x51
                or machine.read(self.VALIDITY, 1) != b'\0'
                or machine.read(0x0307FF99, 3) != b'\1\0\11'
                or machine.read(0x0307FFAC, 1) != b'\0'
                or self._fault_producer is not None or self._fault_messages):
            raise Trap('OT715 virtual battery requires its exact missing-calibration fault producer')
        self._fault_producer = dict(source=source, stack=stack)

    def event_store(self, uc, address, size, data):
        if self._fault_producer is None:
            return
        machine, cpu = self.machine, self.machine.cpu
        pointer, stack = cpu.reg(0), cpu.reg(13)
        # The allocator can yield. A publisher on another task's stack must
        # retain its original behaviour while this producer remains in flight.
        if stack != self._fault_producer['stack'] - 16:
            return
        self.validate()
        source = self._fault_producer['source']
        if (address != self.EVENT_STORE or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(4) != self.CALIBRATION_FAULT
                or cpu.reg(5) != source or stack & 3
                or not 0x03000000 <= stack <= 0x031FFFCC
                or machine.u32(stack + 12) != 0x03C07E15
                or machine.u32(stack + 44) != 0x03C08A33
                or pointer & 3 or not 0x03000000 <= pointer <= 0x031FFFF0
                or machine.read(pointer + 6, 6) != b'\x10\0\xff\xff' + source.to_bytes(2, 'little')):
            raise Trap('OT715 virtual battery missing-calibration queue provenance changed')
        # Capture before original STR/publish. The packet is neither edited nor
        # bypassed; preserve ownership if a save occurs before its next store.
        self._fault_messages[pointer] = source
        self._fault_producer = None

    def event_consumer(self, uc, address, size, data):
        machine, cpu = self.machine, self.machine.cpu
        pointer = cpu.reg(5)
        if pointer not in self._fault_messages:
            return  # Other analog faults retain their original native error path.
        self.validate(initialized=True)
        record, source = cpu.reg(0), self._fault_messages[pointer]
        if (address != self.EVENT_CONSUMER or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(1) != self.CALIBRATION_FAULT
                or cpu.reg(14) != 0x03D0F1F9
                or record & 3 or not 0x03000000 <= record <= 0x031FFFE8
                or self.last_output is None or record != self.last_output - 12):
            raise Trap('OT715 virtual battery fault requires its original typed consumer')
        if (machine.u32(record) != self.COMPONENT_VTABLE
                or machine.read(record + 4, 3) != b'\6\2\0'
                or machine.read(record + 12, 2) != b'\x64\1'
                or machine.read(record + 17, 1) != b'\0'
                or machine.read(record + 18, 1)[0] & ~0x88 != 2
                or machine.read(record + 19, 2) != b'\3\0'
                or self.reports != 1 or self.presence_reports != 1
                or machine.read(pointer + 5, 11) != b'\x80\x10\0\xff\xff'
                   + source.to_bytes(2, 'little') + self.CALIBRATION_FAULT.to_bytes(4, 'little')
                or machine.read(self.VALIDITY, 1) != b'\0'
                or machine.read(0x0307FF99, 1) != b'\1'):
            raise Trap('OT715 virtual battery fault message or native service state changed')
        # Translate the proven absent-calibration notification only at the
        # virtual battery boundary. Original LDR has committed; original5505
        # handler retains initialized/connected flags and publishes notification85.
        # Global analog state9 and the original shared5517 packet stay untouched.
        cpu.set_reg(1, self.CONNECTED_REPORT)
        del self._fault_messages[pointer]
        self.calibration_fault_reports += 1
        machine.trace('battery', 'virtual_battery_calibration_fault_report',
                      original_event=self.CALIBRATION_FAULT, report_event=self.CONNECTED_REPORT,
                      message=pointer, component=record, policy=self.policy, **machine.context())

    def presence(self, uc, address, size, data):
        machine, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) != self.PRESENCE_CALLER:
            return
        self.validate()
        fallback = machine.factory_fallback
        fallback._analog_context(self.PRESENCE_PC)
        record, stack = cpu.reg(4), cpu.reg(13)
        if (address != self.PRESENCE_PC or cpu.cpsr & 0x3F != 0x33 or stack & 3
                or not 0x03000000 <= stack <= 0x031FFFDC
                or record & 3 or not 0x03000000 <= record <= 0x031FFFE8
                or cpu.reg(0) != stack + 4 or cpu.reg(1) != 3
                or (cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (0, 4, 2)
                or machine.u32(record) != self.COMPONENT_VTABLE
                or machine.read(record + 4, 3) != b'\6\0\0'
                or machine.read(record + 0xD, 1) != b'\0'
                or machine.read(record + 0x11, 4) != b'\0\2\3\0'
                or machine.read(self.ANALOG_STATE, 1) != b'\11'
                or machine.read(self.VALIDITY, 1) != b'\0'):
            raise Trap('OT715 virtual battery requires its exact native presence caller')
        # Presence is consumed before the report's summary/percentage path.
        # Validate owned inputs now; a later native cache initialization must
        # not become a false prerequisite for this earlier report.
        from .factory_resources import ANALOG_CACHE_BASE
        if (fallback.analog_ready and machine.read(ANALOG_CACHE_BASE, 168)
                != fallback._analog_cache_bytes):
            raise Trap('OT715 virtual battery converted gauge cache changed')
        pointer, length = fallback.analog_fields[0x54]
        if length != 7 or machine.read(pointer + length - 1, 1) != b'\x64':
            raise Trap('OT715 virtual battery presence lacks its native full input policy')
        # Native classification1 describes operational analog states0..6.
        # Original STRB/return and component branches retain bit1, then set
        # bit3. Bit3's physical meaning remains unknown; no charging bit0 is
        # introduced and the original analog error/calibration state stays9.
        cpu.set_reg(1, 1)
        self.presence_reports += 1
        self.last_presence_output = stack + 4
        machine.trace('battery', 'virtual_battery_presence', classification=1,
                      native_analog_state=9, output=self.last_presence_output,
                      policy=self.policy, **machine.context())

    def report(self, uc, address, size, data):
        machine, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) != self.CALLER:
            return  # Unproved callers retain the original cached-byte getter.
        self.validate(initialized=True)
        fallback = machine.factory_fallback
        fallback._analog_context(self.STORE_PC)
        from .factory_resources import ANALOG_CACHE_BASE, ANALOG_TYPE_GLOBAL
        record, stack = cpu.reg(4), cpu.reg(13)
        if (address != self.STORE_PC or cpu.cpsr & 0x3F != 0x33 or stack & 3
                or record & 3 or not 0x03000000 <= record <= 0x031FFFE8
                or cpu.reg(0) != record + 0xC or cpu.reg(5) != 1
                or machine.u32(record) != self.COMPONENT_VTABLE
                or machine.read(record + 4, 1)[0] != self.COMPONENT_TYPE
                or machine.read(record + 0xD, 1) != b'\1'
                # D42BCE admits entry state0/5, then D42540(1) selects2;
                # original D0D47A commits that state before this getter.
                or machine.read(record + 5, 1)[0] != self.REPORT_STATE
                or cpu.reg(1) != machine.read(self.CACHE, 1)[0]):
            raise Trap('OT715 virtual battery requires its exact native reporting caller')
        battery_type = machine.read(ANALOG_TYPE_GLOBAL, 1)[0]
        if battery_type >= 4:
            raise Trap('OT715 virtual battery type is outside its four gauge rows')
        if machine.read(ANALOG_CACHE_BASE, 168) != fallback._analog_cache_bytes:
            raise Trap('OT715 virtual battery converted gauge cache changed')
        final_point = int.from_bytes(machine.read(
            ANALOG_CACHE_BASE + 112 + 14 * battery_type + 12, 2), 'little')
        percentage_pointer, length = fallback.analog_fields[0x54]
        percentage = machine.read(percentage_pointer + length - 1, 1)[0]
        sample = machine.serial.endpoint.adc_samples[0]
        if final_point != sample or percentage != 100 or length != 7:
            raise Trap('OT715 virtual battery input is not the native full gauge endpoint')
        # Substitute only the getter's source byte. The unchanged STRB/BX still
        # commit the result; native analog caches and validity are untouched.
        cpu.set_reg(1, percentage)
        self.reports += 1
        self.last_output = record + 0xC
        machine.trace('battery', 'virtual_battery_report', sample=sample,
                      percent=percentage, native_cache=machine.read(self.CACHE, 1)[0],
                      output=self.last_output, policy=self.policy, **machine.context())

    def snapshot(self):
        return dict(enabled=True, policy=self.policy, sample=800, nominal_millivolts=4200,
                    percent=100, reports=self.reports, last_output=self.last_output,
                    connected_classification=1, presence_reports=self.presence_reports,
                    last_presence_output=self.last_presence_output,
                    calibration_fault_reports=self.calibration_fault_reports,
                    pending_fault_producer=self._fault_producer,
                    pending_fault_messages=dict(self._fault_messages),
                    limitation='explicit virtual reports; factory/analog/charging state remain native; physical meaning of component bit3 unknown')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
