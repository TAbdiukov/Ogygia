"""Observe the original battery reports from the calibrated virtual board.

The factory checksum, ADC filter, percentage curve, voltage status, reporting
stores and notifications execute natively. No report or event is substituted.
"""
from phoneemu.errors import Trap


POLICY = 'native-calibrated-virtual-battery-v4'


class VirtualBattery:
    STORE_PC, CALLER = 0x03C077B8, 0x03D42C01
    PRESENCE_PC, PRESENCE_CALLER = 0x03C077B0, 0x03D42B91
    CACHE, STATE, VALIDITY = 0x0307FF9F, 0x0307FF9E, 0x030808E7
    ANALOG_STATE = 0x0307FF9B
    COMPONENT_VTABLE, COMPONENT_TYPE = 0x03D4F86C, 6
    CODE_RANGES = ((0x03C0779A, 0x03C077C4), (0x03D42B5E, 0x03D42C68))

    def __init__(self, machine):
        self.machine, self.policy = machine, POLICY
        self.reports = self.presence_reports = 0
        self.last_output = self.last_presence_output = None
        self.hooks = [machine._code_hook(self.report, self.STORE_PC),
                      machine._code_hook(self.presence, self.PRESENCE_PC)]
        self.validate()

    def validate(self, *, initialized=False):
        from .factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_ID_SAMPLE
        m, f = self.machine, self.machine.factory_fallback
        if (self.policy != POLICY or f is None or not f.active
                or type(self.reports) is not int or self.reports < 0
                or type(self.presence_reports) is not int or self.presence_reports < 0):
            raise Trap('OT715 native virtual battery policy or reporting counters changed')
        f.validate_factory_overlay()
        for start, end in self.CODE_RANGES:
            offset = start-0x03A00000
            if m.read(start, end-start) != m.firmware.data[offset:offset+end-start]:
                raise Trap('OT715 native virtual battery reporting code changed')
        expected = {0: ANALOG_BATTERY_SAMPLE, 2: ANALOG_ID_SAMPLE, 6:1023}
        if getattr(getattr(m, 'profile', None), 'serial_cable', False):
            expected[7] = 1023
        if m.serial.endpoint.adc_samples != expected or ANALOG_BATTERY_SAMPLE != 800:
            raise Trap('OT715 native virtual battery requires its bounded ADC input policy')
        if initialized and not f.analog_ready:
            raise Trap('OT715 native virtual battery requires original analog initialization')
        for pointer in (self.last_output, self.last_presence_output):
            if pointer is not None and (type(pointer) is not int
                    or not 0x03000000 <= pointer <= 0x031FFFFF):
                raise Trap('OT715 native virtual battery reporting pointer is invalid')

    def report(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) != self.CALLER:
            return
        self.validate(initialized=True)
        if (cpu.cpsr & 0x3F != 0x33 or address != self.STORE_PC
                or cpu.reg(1) != m.read(self.CACHE, 1)[0]
                or not 0x03000000 <= cpu.reg(0) <= 0x031FFFFF):
            raise Trap('OT715 original battery report source or output changed')
        self.reports += 1
        self.last_output = cpu.reg(0)
        m.trace('battery', 'native_virtual_battery_report', percent=cpu.reg(1),
                policy=self.policy, **m.context())

    def presence(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) != self.PRESENCE_CALLER:
            return
        self.validate(initialized=True)
        state = m.read(self.ANALOG_STATE, 1)[0]
        expected = 1 if state <= 6 else 3 if state == 9 else 4
        if (cpu.cpsr & 0x3F != 0x33 or address != self.PRESENCE_PC
                or cpu.reg(1) != expected
                or not 0x03000000 <= cpu.reg(0) <= 0x031FFFFF):
            raise Trap('OT715 original battery presence source or output changed')
        self.presence_reports += 1
        self.last_presence_output = cpu.reg(0)

    def snapshot(self):
        m = self.machine
        return dict(enabled=True, policy=self.policy, sample=800, nominal_millivolts=4200,
                    percent=m.read(self.CACHE, 1)[0], voltage_status=m.read(self.STATE, 1)[0],
                    factory_validity=m.read(self.VALIDITY, 1)[0],
                    analog_state=m.read(self.ANALOG_STATE, 1)[0],
                    reports=self.reports, presence_reports=self.presence_reports,
                    last_output=self.last_output, last_presence_output=self.last_presence_output,
                    limitation='virtual calibration data; original reporting and power decisions; no measured factory values')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
