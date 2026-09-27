"""Provisional disabled identified classes for one native ADC6 classifier.

Lower bounds1024 lie just outside the configured ten-bit input domain. The
original comparisons produce unmatched21; no physical idle polarity or real
factory calibration is claimed. Upper bounds remain unsupported.
"""
import struct
from types import MappingProxyType

from phoneemu.errors import Trap


DETECTION_FIELDS = MappingProxyType({index: struct.pack('<H', 1024)
                                    for index in (0x63, 0x61, 0x69)})
FIELD_ORDER = (0x63, 0x61, 0x69)
LOAD_PCS = MappingProxyType({0x63: 0x03C20A1E, 0x61: 0x03C20A96, 0x69: 0x03C20AB6})
RESULT_PC = 0x03C20ACC  # After the original STRB21, before native epilogue.
SAMPLES = 0x030842B4
WRAPPER_RETURN, CLASSIFIER_RETURN = 0x03C21859, 0x03C20287
RANGES = ((0x03C2024A, 0x03C20300), (0x03C204D4, 0x03C204F4),
          (0x03C209FE, 0x03C20ACE), (0x03C20B84, 0x03C20B88),
          (0x03C2184A, 0x03C2185C), (0x03C218EC, 0x03C218F0))


class DetectionResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.fields = {index: fallback.analog_fields[index] for index in FIELD_ORDER}
        if any(length != 2 for _, length in self.fields.values()):
            raise Trap('OT715 detection lower bounds require exactly one halfword each')
        self.code = [(start, fallback._original(start, end - start)) for start, end in RANGES]
        self.reads = {index: 0 for index in FIELD_ORDER}
        self.classifications = 0
        self._call = None
        self.hooks = [self.machine._code_hook(self.load, pc) for pc in LOAD_PCS.values()]
        self.hooks.append(self.machine._code_hook(self.result, RESULT_PC))

    def validate(self):
        if not self.fallback.active:
            raise Trap('OT715 detection lower bounds require their active factory profile')
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != DETECTION_FIELDS[index]:
                raise Trap(f'OT715 detection lower bound {0x1100 + index:#06x} changed')
        address, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 detection resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 detection native code changed at {address:#010x}')

    def _samples(self):
        if self.machine.read(SAMPLES, 4) != struct.pack('<HH', 1023, 1023):
            raise Trap('OT715 detection requires its exact native two-full-scale-sample context')

    def field(self, index, *, length):
        self.validate()
        if index not in DETECTION_FIELDS:
            raise Trap('OT715 detection has no supplied threshold for this field')
        if length:
            return  # Typed metadata does not authorize reading a value.
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3
                or cpu.reg(1) != 0x1100 + index or cpu.reg(2) != stack
                or cpu.reg(14) != WRAPPER_RETURN or cpu.reg(4) != stack + 32
                or (cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (1023, 21, 0x1169)
                or self.machine.u32(stack + 4) != LOAD_PCS[index] + 1
                or self.machine.u32(stack + 28) != CLASSIFIER_RETURN):
            raise Trap('OT715 detection requires its exact native selector3 caller and mean')
        self._samples()
        if self._call is None:
            if index != FIELD_ORDER[0]:
                raise Trap('OT715 detection requires its exact native lower-bound order')
            self._call = dict(output=stack + 32, next=0, pending=None)
        call = self._call
        if (call['output'] != stack + 32 or call['pending'] is not None
                or call['next'] >= len(FIELD_ORDER) or FIELD_ORDER[call['next']] != index):
            raise Trap('OT715 detection requires its exact native lower-bound order')
        call['pending'] = index

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate()
        self._samples()
        cpu, call = self.machine.cpu, self._call
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(4) != call['output']
                or cpu.reg(13) != call['output'] - 24
                or (cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (1023, 21, 0x1169)
                or self.machine.u32(cpu.reg(13) + 20) != CLASSIFIER_RETURN):
            raise Trap('OT715 detection exact native classifier context changed')

    def load(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        index = self._call['pending']
        if (index not in LOAD_PCS or LOAD_PCS[index] != address
                or self.machine.cpu.reg(0) != self.fields[index][0]):
            raise Trap('OT715 detection original halfword load pointer or order changed')
        self.reads[index] += 1
        self._call['pending'] = None
        self._call['next'] += 1

    def result(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        if (self._call['pending'] is not None or self._call['next'] != len(FIELD_ORDER)
                or self.machine.read(self._call['output'], 1) != b'\x15'):
            raise Trap('OT715 detection original unmatched result or lower-bound sequence changed')
        self.classifications += 1
        self._call = None
        self.machine.trace('hle', 'detection_unmatched', selector=3, sample=1023, result=21,
                           confidence='PROVISIONAL disabled identified classes; physical polarity unknown',
                           **self.machine.context())

    def snapshot(self):
        return dict(lower_bounds={f'{0x1100 + index:#06x}': 1024 for index in FIELD_ORDER},
                    reads={f'{0x1100 + index:#06x}': count for index, count in self.reads.items()},
                    classifications=self.classifications, active=self._call is not None,
                    limitation='exact selector3/two1023-sample unmatched21 policy; no recovered calibration')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
