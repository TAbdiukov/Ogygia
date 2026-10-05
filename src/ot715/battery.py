"""Explicit connected/full virtual battery at original reporting boundaries.

The original store/return and UI rendering execute. Factory validity, analog
cache, charge/RF state and ADC acquisition/completion remain native.
"""
from phoneemu.errors import Trap


POLICY = 'connected-full-native-report-v2'


class VirtualBattery:
    STORE_PC, CALLER = 0x03C077B8, 0x03D42C01
    PRESENCE_PC, PRESENCE_CALLER = 0x03C077B0, 0x03D42B91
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
                   (0x03D42600, 0x03D42680))

    def __init__(self, machine):
        self.machine = machine
        self.policy = POLICY
        self.reports = 0
        self.last_output = None
        self.presence_reports = 0
        self.last_presence_output = None
        self.code = self._original_code()
        self.validate()
        self.hook = machine._code_hook(self.report, self.STORE_PC)
        self.hooks = [self.hook, machine._code_hook(self.presence, self.PRESENCE_PC)]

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
                or self.code != self._original_code()):
            raise Trap('OT715 virtual battery policy or original provenance changed')
        for address, expected in self.code:
            if machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 virtual battery original code changed at {address:#010x}')
        endpoint = machine.serial.endpoint
        if (ANALOG_BATTERY_SAMPLE != 800 or endpoint.adc_samples !=
                {0: ANALOG_BATTERY_SAMPLE, 2: ANALOG_ID_SAMPLE, 6: 1023}):
            raise Trap('OT715 virtual battery requires its full virtual ADC input policy')
        # A restored conversion must keep its captured sample and deadline;
        # never resample or restart it when installing a reporting provider.
        if endpoint.adc_channel == 0 and endpoint.adc_sample != ANALOG_BATTERY_SAMPLE:
            raise Trap('OT715 virtual battery saved ADC sample differs from its input policy')
        if initialized and not fallback.analog_ready:
            raise Trap('OT715 virtual battery requires original analog initialization')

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
                    limitation='explicit virtual reports; factory/analog/charging state remain native; physical meaning of component bit3 unknown')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
