"""Optional OT-715 virtual cable at the missing board/factory-data boundary.

The original PMIC E0 input bit6 starts logical ADC9 (hardware channel7), whose
1988 reply is classified by original 03C20442/03C209FE. The erased factory
bounds116B/116A are provisionally [1023,1023] for the explicit virtual cable.
No GUI bit, AT parser, classification result or UART session is substituted.
"""
import struct
from types import MappingProxyType

from phoneemu.errors import Trap


CABLE_SAMPLE = 1023
CABLE_FIELDS = MappingProxyType({index: struct.pack('<H', CABLE_SAMPLE)
                                for index in (0x6B, 0x6A)})
# Native03C05C54 uses zero for edge-timer auto-baud, or the established
# selector switch for fixed baud. Seven is also the native wired opener's
# default19200 setting. This is explicit virtual cable configuration.
CABLE_BAUD_FIELDS = MappingProxyType({0x0B: b'\x07'})
FIELD_ORDER = (0x6B, 0x6A)
LOAD_PCS = MappingProxyType({0x6B: 0x03C20A3C, 0x6A: 0x03C20A4A})
ACQUIRED_PC, PRODUCER_PC, RESULT_PC = 0x03C08C68, 0x03C2046C, 0x03C20AAE
WRAPPER_RETURN, CLASSIFIER_RETURN = 0x03C21859, 0x03C20477
REQUEST, SAMPLE, GENERATION, CANCELLED = 0x030842CC, 0x030842B8, 0x030842BF, 0x030842C0
RANGES = ((0x03C20442, 0x03C20490), (0x03C209FE, 0x03C20ACE),
          (0x03C2184A, 0x03C2185C), (0x03C218EC, 0x03C218F0),
          (0x03C46BEC, 0x03C46BF4), (0x03C08BCE, 0x03C08CA6))


class SerialCableBaudGuard:
    """Bound130B to the native port0 fixed-baud setup, not parser results."""
    PORT = 0x03081F50
    LOAD_PC, APPLY_PC, RETURN_PC = 0x03C05C98, 0x03C41430, 0x03C05E58

    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x13)
        indices = self.machine.read(record['index_table'] + 2 * 0x0B, 4)
        offset, end = (int.from_bytes(indices[i:i + 2], 'little') for i in (0, 2))
        self.pointer = record['node'] + 4 + offset
        if end - offset != 1:
            raise Trap('OT715 virtual cable130B requires one fixed-baud selector byte')
        self.record = record['node'], self.machine.read(record['node'], record['size'])
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C05C54, 0x03C05E5E - 0x03C05C54), (0x03C05FE8, 0x10),
            (0x03E25FCE, 0x22), (0x03E25CA6, 0x03E25D34 - 0x03E25CA6),
            (self.APPLY_PC, 0x10),
        )]
        self.low_code = [(pc, fallback.raw[0x507188 + pc:0x507188 + pc + length])
                         for pc, length in ((0x6738, 8), (0x7498, 0x1D4),
                                            (0x767C, 0x1C), (0x7942, 0x26),
                                            (0x7A40, 8), (0x30F58, 24))]
        self.loads = self.applications = 0
        self._stack = self._phase = None
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, self.LOAD_PC), (self.apply, self.APPLY_PC),
            (self.returned, self.RETURN_PC))]

    def validate(self, *, copied=False):
        if not self.machine.profile.serial_cable:
            raise Trap('OT715 virtual cable130B requires the explicit cable profile')
        address, expected = self.record
        if (self.machine.read(self.pointer, 1) != CABLE_BAUD_FIELDS[0x0B] or
                self.machine.read(address, len(expected)) != expected):
            raise Trap('OT715 virtual cable130B fixed-baud byte/record changed')
        for address, expected in self.code + (self.low_code if copied else []):
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 virtual cable130B original code changed at {address:#010x}')
        if (any(type(value) is not int or value < 0 for value in (self.loads, self.applications)) or
                self._phase not in (None, 'getter', 'loaded', 'applying') or
                ((self._stack is None) != (self._phase is None)) or
                (self._stack is not None and
                 (type(self._stack) is not int or self._stack & 3 or
                  not 0x03000000 <= self._stack < 0x030FFFF0))):
            raise Trap('OT715 virtual cable130B saved consumer state is invalid')

    def _caller(self, stack):
        cpu = self.machine.cpu
        expected_r7 = 0xFFFE if self._phase in ('loaded', 'applying') else 0
        if (type(stack) is not int or stack & 3 or not 0x03000000 <= stack < 0x030FFFF0 or
                cpu.cpsr & 0x3F != 0x33 or cpu.reg(4) != self.PORT or cpu.reg(7) != expected_r7 or
                self.machine.u32(self.PORT) != 0x0600A000 or
                self.machine.u32(stack + 0x2C) != 0x03E25FE9):
            raise Trap('OT715 virtual cable130B requires its exact original wired caller: '
                       f'cpsr={cpu.cpsr:#x}, r4={cpu.reg(4):#x}, r7={cpu.reg(7):#x}, '
                       f'port={self.machine.u32(self.PORT):#x}, stack={stack:#x}')

    def field(self, *, length):
        self.validate(copied=not length)
        if length:
            return
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        self._caller(stack)
        if (stack & 3 or cpu.reg(2) != stack + 0x10 or cpu.reg(14) != 0x03C05C89 or
                self._phase is not None):
            raise Trap('OT715 virtual cable130B original getter stack/output changed')
        self._stack, self._phase = stack, 'getter'

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate(copied=True)
        if self.machine.cpu.reg(13) != self._stack:
            raise Trap('OT715 virtual cable130B original consumer stack changed')
        self._caller(self._stack)

    def load(self, uc, address, size, data):
        if self._phase is None:
            return
        self._consumer(address)
        if self._phase != 'getter' or self.machine.cpu.reg(0) != self.pointer:
            raise Trap('OT715 virtual cable130B original byte pointer changed')
        self.loads += 1
        self._phase = 'loaded'

    def apply(self, uc, address, size, data):
        cpu = self.machine.cpu
        if self._phase is None or cpu.reg(14) != 0x03C05E33:
            return
        self._consumer(address)
        actual = tuple(cpu.reg(i) for i in range(4))
        copied = self.machine.read(self._stack + 4, 12)
        # C05E2A loads a 12-byte native structure into three words. Its flag
        # and line-format words each end with one unused padding byte; its
        # halfword divisor has two. 7524 reads the fields with LDRB/LDRH,
        # preserving padding through its copy. Bind every copied byte while
        # validating the established flags, divisor and line-format fields.
        if (self._phase != 'loaded' or actual[0] != 0 or
                (actual[1] & 0x00FFFFFF) != 0x00010001 or
                (actual[2] & 0xFFFF) != 0x29 or (actual[3] & 0x00FFFFFF) != 3 or
                struct.pack('<3I', *actual[1:]) != copied or
                self.machine.read(self.PORT + 0x1A, 12) != copied):
            raise Trap(f'OT715 virtual cable130B original fixed-baud arguments changed: {actual}')
        self._phase = 'applying'

    def returned(self, uc, address, size, data):
        if self._phase is None:
            return
        self._consumer(address)
        if (self._phase != 'applying' or self.machine.cpu.reg(0) != 0x0600A000 or
                self.machine.read(self.PORT + 0x1082, 1) != b'\0'):
            raise Trap('OT715 virtual cable130B original fixed-baud setup did not complete')
        self.applications += 1
        self._phase = self._stack = None
        self.machine.trace('hle', 'serial_cable_fixed_baud', resource=0x130B,
                           selector=7, baud=19200, divisor=0x29,
                           confidence='PROVISIONAL virtual cable; native configuration executes',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x130B, selector=7, baud=19200,
                    loads=self.loads, applications=self.applications, phase=self._phase,
                    limitation='explicit virtual cable fixed baud; native auto-baud unsupported')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()


class SerialAccessoryPins:
    """Two observed GPIO reads for the optional boot-connected cable.

    GPIO8084 retains the original driver's mode writes. GPIO8090's bit15
    is an explicit low virtual cable input, not an invented reset register.
    No extra GPIO event is scheduled: boot detection reads PMIC E0.bit6.
    Hotplug and other consumers remain unsupported.
    """
    MMIO_RANGES = ((0x06008084, 0x06008086), (0x06008090, 0x06008092))
    READ_PCS = {0x06008084: 0x03C20FE0, 0x06008090: 0x03C209E0}

    def __init__(self, trace=None, context=None, *, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('OT715 virtual cable GPIO selection must be boolean')
        self.trace, self.context, self.enabled = trace, context, enabled
        self.registers = {}
        self.reads = self.writes = 0

    def _access(self, address, width):
        if not self.enabled or address not in self.READ_PCS or width != 2:
            raise Trap(f'OT715 virtual cable unsupported GPIO access {address:#010x}/{width}')

    def read(self, address, width):
        self._access(address, width)
        context = self.context() if self.context is not None else {}
        pc = context.get('pc')
        # Original03CF0668 programs the pin-mux tables with a read/modify/write
        # at06EC/06F2. Its otherwise-unobserved initial configuration is local
        # provisional zero; only the detector's separate input is modeled.
        if pc not in (self.READ_PCS[address], 0x03CF06EC):
            raise Trap('OT715 virtual cable GPIO requires its exact native detector consumer')
        if (pc != 0x03CF06EC and address == 0x06008084
                and address not in self.registers):
            raise Trap('OT715 virtual cable GPIO mode has not been initialized by the native driver')
        value = self.registers.get(address, 0) & 7
        self.reads += 1
        if self.trace:
            self.trace('serial', 'serial_accessory_gpio_read', address=address, value=value,
                       confidence='native mode; PROVISIONAL low virtual cable input', **context)
        return value

    def write(self, address, width, value):
        self._access(address, width)
        if type(value) is not int or value < 0 or value & ~0x8007:
            raise Trap('OT715 virtual cable GPIO supports only native three-bit modes and bit15 writes')
        # Mode and acknowledge writes never change the external virtual pin.
        # Its interrupt electrical model is unknown and is not synthesized.
        self.registers[address] = value & 7
        self.writes += 1

    def validate_state(self):
        if (type(self.enabled) is not bool or not self.enabled or
                type(self.registers) is not dict or
                set(self.registers) - set(self.READ_PCS) or
                any(type(value) is not int or not 0 <= value <= 7
                    for value in self.registers.values()) or
                any(type(value) is not int or value < 0 for value in (self.reads, self.writes))):
            raise ValueError('Saved OT715 virtual cable GPIO state differs from its bounded policy')

    def snapshot(self):
        return dict(enabled=self.enabled, registers=dict(self.registers),
                    reads=self.reads, writes=self.writes,
                    limitation='boot-connected virtual cable; hotplug GPIO IRQs unknown')


class SerialAccessoryGuard:
    """Authorize only the real completed ADC9 consumer and its two bounds."""

    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.fields = {index: fallback.analog_fields[index] for index in FIELD_ORDER}
        if any(length != 2 for _, length in self.fields.values()):
            raise Trap('OT715 virtual cable bounds require exactly one halfword each')
        self.code = [(start, fallback._original(start, end - start)) for start, end in RANGES]
        self.reads = {index: 0 for index in FIELD_ORDER}
        self.classifications = 0
        self._acquired = None
        self._call = None
        self.hooks = [self.machine._code_hook(self.acquired, ACQUIRED_PC),
                      self.machine._code_hook(self.producer, PRODUCER_PC),
                      *(self.machine._code_hook(self.load, pc) for pc in LOAD_PCS.values()),
                      self.machine._code_hook(self.result, RESULT_PC)]

    def validate(self):
        if not self.fallback.active or not self.machine.profile.serial_cable:
            raise Trap('OT715 virtual cable bounds require the explicit active cable profile')
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != CABLE_FIELDS[index]:
                raise Trap(f'OT715 virtual cable bound {0x1100 + index:#06x} changed')
        address, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 virtual cable factory metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 virtual cable original code changed at {address:#010x}')
        endpoint = self.machine.serial.endpoint
        if (endpoint.adc_samples is None or endpoint.adc_samples.get(7) != CABLE_SAMPLE or
                endpoint.board_status0 is None or not endpoint.board_status0 & 0x40):
            raise Trap('OT715 virtual cable requires its PMIC input and ADC7 sample')
        if (type(self.reads) is not dict or set(self.reads) != set(FIELD_ORDER) or
                any(type(value) is not int or value < 0 for value in self.reads.values()) or
                type(self.classifications) is not int or self.classifications < 0):
            raise Trap('OT715 virtual cable saved counters are invalid')
        for state, keys in ((self._acquired, {'packet', 'generation'}),
                            (self._call, {'packet', 'output', 'next', 'pending'})):
            if state is None:
                continue
            if (type(state) is not dict or set(state) != keys or
                    type(state['packet']) is not int or state['packet'] & 3 or
                    not 0x03000000 <= state['packet'] <= 0x031FFFE8):
                raise Trap('OT715 virtual cable saved producer state is invalid')
        if (self._acquired is not None and
                (type(self._acquired['generation']) is not bytes or
                 len(self._acquired['generation']) != 2)):
            raise Trap('OT715 virtual cable saved ADC generation is invalid')
        if self._call is not None:
            call = self._call
            if (type(call['output']) is not int or call['output'] & 3 or
                    not 0x00100000 <= call['output'] <= 0x031FFFE8 or
                    type(call['next']) is not int or not 0 <= call['next'] <= 2 or
                    call['pending'] is not None and call['pending'] not in FIELD_ORDER):
                raise Trap('OT715 virtual cable saved classifier state is invalid')

    def _source(self):
        call = self._call
        if call is None:
            raise Trap('OT715 virtual cable requires its original completed ADC9 producer')
        packet = call['packet']
        if (self.machine.u32(REQUEST + 0x10) != packet or
                self.machine.read(REQUEST + 0x14, 1) != b'\x09' or
                self.machine.u32(packet + 0x0C) != 0x1988 or
                self.machine.read(packet + 0x10, 3) != struct.pack('<HB', CABLE_SAMPLE, 9) or
                self.machine.read(packet + 0x14, 2) !=
                self.machine.read(GENERATION, 1) + b'\0' or
                self.machine.read(CANCELLED, 1) != b'\0' or
                self.machine.read(SAMPLE, 2) != struct.pack('<H', CABLE_SAMPLE)):
            raise Trap('OT715 virtual cable native ADC9 source, generation or completion changed')

    def acquired(self, uc, address, size, data):
        cpu = self.machine.cpu
        if cpu.reg(5) != 9:
            return  # Other original ADC callbacks do not belong to this input.
        self.fallback._context_guard(address)
        self.validate()
        endpoint, packet = self.machine.serial.endpoint, cpu.reg(7)
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(4) != CABLE_SAMPLE or
                cpu.reg(6) != 0x0307FEF4 or packet & 3 or
                not 0x03000000 <= packet <= 0x031FFFE8 or
                self.machine.u32(0x0307FEF8) != REQUEST or
                self.machine.u32(REQUEST + 0x10) != packet or
                self.machine.read(REQUEST + 0x14, 1) != b'\x09' or
                self.machine.u32(packet + 0x0C) != 0x1988 or
                endpoint.adc_channel != 7 or endpoint.adc_sample != CABLE_SAMPLE or
                not endpoint.adc_ready or self._acquired is not None):
            raise Trap('OT715 virtual cable requires its original completed hardware ADC7 callback')
        self._acquired = dict(packet=packet, generation=self.machine.read(packet + 0x14, 2))

    def producer(self, uc, address, size, data):
        self.fallback._context_guard(address)
        self.validate()
        cpu = self.machine.cpu
        packet, stack = cpu.reg(0), cpu.reg(13)
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3 or packet & 3 or
                not 0x03000000 <= packet <= 0x031FFFE8 or
                cpu.reg(1) != CABLE_SAMPLE or cpu.reg(4) != SAMPLE or
                cpu.reg(5) != 0x030842A8 or self.machine.u32(stack + 4) != packet or
                self._call is not None or self._acquired is None or
                self._acquired['packet'] != packet or
                self._acquired['generation'] != self.machine.read(packet + 0x14, 2)):
            raise Trap('OT715 virtual cable requires its exact native ADC9 reply consumer')
        self._call = dict(packet=packet, output=stack, next=0, pending=None)
        self._source()
        self._acquired = None

    def field(self, index, *, length):
        self.validate()
        if index not in CABLE_FIELDS:
            raise Trap('OT715 virtual cable has no supplied threshold for this field')
        if length:
            return  # Metadata does not authorize a later value access.
        self._source()
        cpu, call = self.machine.cpu, self._call
        stack = cpu.reg(13)
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3 or
                cpu.reg(1) != 0x1100 + index or cpu.reg(2) != stack or
                cpu.reg(14) != WRAPPER_RETURN or cpu.reg(4) != stack + 32 or
                (cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (CABLE_SAMPLE, 21, 0x1169) or
                call['output'] != cpu.reg(4) or
                self.machine.u32(stack + 4) != LOAD_PCS[index] + 1 or
                self.machine.u32(stack + 28) != CLASSIFIER_RETURN or
                call['pending'] is not None or call['next'] >= len(FIELD_ORDER) or
                FIELD_ORDER[call['next']] != index):
            raise Trap('OT715 virtual cable requires its exact native selector2 caller and bound order')
        call['pending'] = index

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate()
        self._source()
        cpu, call = self.machine.cpu, self._call
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(4) != call['output'] or
                cpu.reg(13) != call['output'] - 24 or
                (cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (CABLE_SAMPLE, 21, 0x1169) or
                self.machine.u32(cpu.reg(13) + 20) != CLASSIFIER_RETURN):
            raise Trap('OT715 virtual cable original classifier context changed')

    def load(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        index = self._call['pending']
        if (index not in LOAD_PCS or LOAD_PCS[index] != address or
                self.machine.cpu.reg(0) != self.fields[index][0]):
            raise Trap('OT715 virtual cable original halfword load pointer or order changed')
        self.reads[index] += 1
        self._call['pending'] = None
        self._call['next'] += 1

    def result(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        if (self._call['pending'] is not None or self._call['next'] != len(FIELD_ORDER) or
                self.machine.read(self._call['output'], 1) != b'\x0e'):
            raise Trap('OT715 virtual cable original class14 store or bound sequence changed')
        self.classifications += 1
        self._call = None
        self.machine.trace('hle', 'serial_accessory_classified', selector=2,
                           sample=CABLE_SAMPLE, result=14,
                           confidence='PROVISIONAL virtual cable factory bounds; native classifier',
                           **self.machine.context())

    def snapshot(self):
        return dict(policy='explicit virtual wired cable; physical calibration unknown',
                    bounds={f'{0x1100 + index:#06x}': CABLE_SAMPLE for index in FIELD_ORDER},
                    reads={f'{0x1100 + index:#06x}': value for index, value in self.reads.items()},
                    classifications=self.classifications, active=self._call is not None,
                    acquired=self._acquired is not None)

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
