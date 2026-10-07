"""Bounded virtual RF data for the original OT-715 resource lifecycle.

The compiled index tables prove sizes, not physical calibration magnitudes.
Header-only coefficient lists and empty binding selectors are explicit virtual
board policy; the physical command identity of the list header is unknown. Native opens, pointer caches, allocation, copies and releases execute;
these records do not supply a radio response, network or completion status.
Tag22 remains the existing original payload and is not duplicated here.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


RADIO_POLICY = 'ot715-virtual-rf-header-only-coefficients-v2'


def unretired_code_ranges(ranges, retired=()):
    """Keep every code byte outside the original terminal RAM copy extent."""
    for start, end, delta in ranges:
        spans = [(start, end)]
        for low, high in retired:
            spans = [(a, b) for first, last in spans
                     for a, b in ((first, min(last, low)), (max(first, high), last))
                     if a < b]
        for first, last in spans:
            yield first, last, delta

RADIO_METADATA = MappingProxyType({0x20: (0x03F0C0D4, 13),
                                  0x21: (0x03F0C0FC, 33)})
# Fixed construction layout; saved record dictionaries cannot relocate an
# otherwise identical field and turn a different address into an owner.
RADIO_NODE_OFFSETS = MappingProxyType({0x20: 0x920, 0x21: 0x960})
RADIO_INDICES = MappingProxyType({
    0x20: (4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 18, 29, 40, 60),
    0x21: (4, 244, 500, 858, 1034, 1290, 1546, 1898, 2058,
           2314, 2570, 2922, 3066, 3068, 3070, 3071, 3072,
           3073, 3074, 3075, 3076, 3078, 3080, 3081, 3082,
           3083, 3084, 3086, 3214, 3246, 3248, 3256, 3280, 3316),
})


def _fields(tag):
    indices = RADIO_INDICES[tag]
    values = {index: bytes(end-start) for index, (start, end) in
              enumerate(zip(indices, indices[1:]))}
    if tag == 0x20:
        # CC158C fills flags from byte0, then reads ten bounded exception
        # indices starting at the same byte. FF skips every remaining index.
        values[0x0A] = values[0x0B] = b'\0' + b'\xff' * 10
        # CC1606 recognizes FFFF before indexing its native binding table.
        values[0x0C] = b'\xff\xff' * 10
    if tag == 0x21:
        # CB91BE/91C8/91CE derives the halfword count from the header high
        # byte and copies that count INCLUDING the header. A zero count
        # leaves the allocated heap header untouched; 14B10 later rereads it.
        # LE 0100 is one copied header, with no coefficient payload. Its low
        # command byte is explicit virtual policy, not recovered RF semantics.
        for index in (0, 4, 8):
            values[index] = b'\x00\x01' + values[index][2:]
    return MappingProxyType(values)


RADIO_FIELDS = MappingProxyType({tag: _fields(tag) for tag in RADIO_METADATA})
# identifier -> (native initializer BL instruction, output pointer cache).
RADIO_GETTERS = MappingProxyType({
    0x2000: (0x03CB8E7E, 0x030950E4),
    0x2001: (0x03CB8E8A, 0x03094680),
    0x2002: (0x03CB8E96, 0x03094810),
    0x2003: (0x03CB8EA2, 0x03098628),
    0x2004: (0x03CB8EAE, 0x0309862C),
    0x2005: (0x03CB8EBA, 0x03095070),
    0x2006: (0x03CB8EC6, 0x03095074),
    0x2007: (0x03CB8E72, 0x0309481C),
    0x2008: (0x03CB9154, 0x03097720),
    0x2009: (0x03CB9148, 0x030959D8),
    0x200A: (0x03CB9160, 0x03093F7C),
    0x200B: (0x03CB916E, 0x03093F80),
    0x200C: (0x03CB917C, 0x03093F84),
    0x2100: (0x03CB8ED4, 0x03093F4C),
    0x2101: (0x03CB8EE2, 0x03093F64),
    0x2102: (0x03CB8EEE, 0x030939B0),
    0x2103: (0x03CB9000, 0x030939BC),
    0x2104: (0x03CB8EFC, 0x03093F50),
    0x2105: (0x03CB8F0A, 0x03093F68),
    0x2106: (0x03CB8F16, 0x030939B4),
    0x2107: (0x03CB900C, 0x030939C0),
    0x2108: (0x03CB8F22, 0x03093F54),
    0x2109: (0x03CB8F30, 0x03093F6C),
    0x210A: (0x03CB8F3C, 0x030939B8),
    0x210B: (0x03CB9018, 0x030939C4),
    0x210E: (0x03CB8F6C, 0x03093F34),
    0x210F: (0x03CB8F78, 0x03093F38),
    0x2110: (0x03CB8F84, 0x03093F3C),
    0x2111: (0x03CB8F90, 0x03093F40),
    0x2112: (0x03CB8F54, 0x030950F4),
    0x2113: (0x03CB8FA8, 0x030950FC),
    0x2114: (0x03CB8FCC, 0x03095108),
    0x2115: (0x03CB8FD8, 0x0309510C),
    0x2116: (0x03CB8FB4, 0x03095100),
    0x2117: (0x03CB8F60, 0x03098630),
    0x2118: (0x03CB8F9C, 0x030950F8),
    0x2119: (0x03CB8F48, 0x030950F0),
    0x211A: (0x03CB8FC0, 0x03095104),
    0x211B: (0x03CB8FE6, 0x03093F70),
    0x211C: (0x03CB8FF4, 0x03093F74),
    0x211D: (0x03CB9026, 0x03093F78),
    0x211E: (0x03CB9032, 0x030959CC),
    0x211F: (0x03CB9132, 0x030959D0),
    0x2120: (0x03CB913E, 0x030959D4),
})


class RadioResourceGuard:
    """Permit data access only through the proved native RF initializer."""
    ROM_RANGES = ((0x03CB8D7C, 0x03CB9446),
                  (0x03CDB36C, 0x03CDB39C),
                  (0x03CC158C, 0x03CC1684),
                  (0x03CC88A4, 0x03CC89F6))
    COPIED_RANGES = ((0x16F2E, 0x1700C), (0x2FB08, 0x2FB38))

    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.reads = 0

    def validate(self, *, copied=False):
        if not self.fallback.active:
            raise Trap('OT715 virtual RF resources require the active factory profile')
        if type(self.reads) is not int or self.reads < 0:
            raise Trap('OT715 virtual RF resource read counter is malformed')
        self.fallback.validate_radio_original()
        for tag, (address, count) in RADIO_METADATA.items():
            indices = RADIO_INDICES[tag]
            expected = self.fallback._original(address, 10 + 2*(count+1))
            if (self.machine.read(address, len(expected)) != expected
                    or self.machine.read(address+10, 2*(count+1)) !=
                       b''.join(value.to_bytes(2, 'little') for value in indices)):
                raise Trap('OT715 virtual RF original index metadata changed')
            rows = [row for row in self.fallback.records if row['tag'] == tag]
            if len(rows) != 1:
                raise Trap('OT715 virtual RF resource ownership is ambiguous')
            row = rows[0]
            from .factory_resources import SYNTHETIC_BASE, SYNTHETIC_SIZE
            node = row['node']
            if (type(node) is not int or node != SYNTHETIC_BASE+RADIO_NODE_OFFSETS[tag] or not SYNTHETIC_BASE <= node
                    or node+4+indices[-1] > SYNTHETIC_BASE+SYNTHETIC_SIZE
                    or type(row['size']) is not int or row['size'] != 4+indices[-1]
                    or row['count'] != count or row['index_table'] != address+10
                    or row['kind'] != 0x1001
                    or self.machine.read(node+4, 4) != tag.to_bytes(2, 'little')+b'\x01\x10'):
                raise Trap('OT715 virtual RF record extent, metadata or kind changed')
            for index, value in RADIO_FIELDS[tag].items():
                if self.machine.read(node+4+indices[index], len(value)) != value:
                    raise Trap(f'OT715 virtual RF field{(tag<<8)|index:04x} changed')
        for start, end in self.ROM_RANGES:
            if self.machine.read(start, end-start) != self.fallback._original(start, end-start):
                raise Trap(f'OT715 virtual RF original consumer code changed at {start:#010x}')
        if copied:
            for start, end in self.COPIED_RANGES:
                expected = self.fallback.raw[start+0x507188:end+0x507188]
                if self.machine.read(start, end-start) != expected:
                    raise Trap('OT715 virtual RF copied resource wrapper changed')

    def field(self, identifier, *, length):
        self.validate()
        if length:
            return  # Metadata does not authorize an additional data consumer.
        cpu = self.machine.cpu
        expected = RADIO_GETTERS.get(identifier)
        if expected is None or expected[1] == 0:
            raise Trap('OT715 virtual RF field has no proved native initializer getter')
        caller, output = expected
        slot = 0x030986B4 + 2*((identifier>>8)-0x20)
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(14) != 0x17003
                or cpu.reg(1) != identifier or cpu.reg(2) != output
                or cpu.reg(4) != 0x0309866C or cpu.reg(13) & 3
                or self.machine.u32(cpu.reg(13)+12) != caller+5
                or cpu.reg(0) != int.from_bytes(self.machine.read(slot, 2), 'little')):
            raise Trap('OT715 virtual RF field requires its exact native initializer owner and output')
        self.validate(copied=True)
        self.reads += 1

    def validate_state(self):
        # RF pointer caches are native state, independent of the saved read
        # counter. A forged zero counter must not suppress copied-code proof.
        from .factory_resources import SYNTHETIC_BASE, SYNTHETIC_SIZE
        copied = self.reads > 0 or any(SYNTHETIC_BASE <= self.machine.u32(output) < SYNTHETIC_BASE+SYNTHETIC_SIZE
                                      for _, output in RADIO_GETTERS.values())
        # Original16F2E opens actual owners before the first getter/cache store.
        # Erased prebootstrap FFFF slots and unopened zero descriptors do not
        # establish a copied wrapper; a matching live20/21 owner does.
        for i,tag in enumerate((0x20,0x21)):
            handle=int.from_bytes(self.machine.read(0x030986B4+2*i,2),'little')
            if handle < 50:
                descriptor=self.machine.read(0x0308432C+16*handle,16)
                if (int.from_bytes(descriptor[:2],'little') == tag
                        and int.from_bytes(descriptor[4:8],'little') == SYNTHETIC_BASE+RADIO_NODE_OFFSETS[tag]+4
                        and descriptor[12] != 0):
                    copied=True
        self.validate(copied=copied)

    def snapshot(self):
        return dict(policy=RADIO_POLICY, reads=self.reads,
                    confidence='virtual_board_policy; physical RF calibration remains unknown')


class RadioTransportGuard:
    """Native-owned RF publications with TX completion and no DSP RX/status.

    The header-only 0100 command is explicit virtual policy. The larger
    5A5A/4F5B/5A5B headers and sizes are produced by original ROM instructions;
    their zero coefficient payloads are virtual, and physical RF effects unknown.
    """
    PACKET = (0x013A, 0x0100)
    BLOCK_PACKETS = ((0x5A5A, 0) + (0,)*88, (0x4F5B, 0) + (0,)*77,
                     (0x5A5A, 1) + (0,)*88, (0x5A5B, 1) + (0,)*88)
    PARAMETER_PACKET = (0x02FE, 0x0A11)
    PARAMETER_SOURCE = 0x0309807C
    PARAMETER_INPUTS = (1, 2, 1, 1)  # E1, DE, DD, DC; original masked fields.
    CONFIGURATION_PACKET = (0x0231, 0)
    CONFIGURATION_SOURCE = 0x0309792A
    CONFIGURATION_BUFFER_SIZE = 1238
    CONFIGURATION_FRAME = b''.join(w.to_bytes(4,'little') for w in
        (8,0x03093964,0,0x03093E00,0x03098624,0x03CB4375))
    CALLBACKS = (0x03CB994D, 0x03CB9959, 0x03CC8975,
                 0x03CC8981, 0x03CC89F7, 0x03CC8A0F)
    COMMAND_COUNT = 4  # Header-only packet includes two zero-length commands.
    TX_TICKS = 2  # Declared virtual-board RF transport, not physical RF timing.
    COPY_SLOTS = (0x03093F58, 0x03093F5C, 0x03093F60)
    SOURCE_SLOTS = (0x03093F4C, 0x03093F50, 0x03093F54)
    BLOCK_SLOTS = (0x030959BC, 0x030959C0, 0x030959C4, 0x030959C8)
    RANGES = ((0x03CB8C96, 0x03CB8D9A, -0x03A00000),
              (0x03CB9044, 0x03CB9090, -0x03A00000),
              (0x03CC02B8, 0x03CC039A, -0x03A00000),
              (0x03CC0400, 0x03CC04DC, -0x03A00000),
              (0x03CCA2D8, 0x03CCA2E8, -0x03A00000),
              (0x03CD87DA, 0x03CD8860, -0x03A00000),
              (0x03CDB56C, 0x03CDB59C, -0x03A00000),
              (0x03CDB7AC, 0x03CDB7BC, -0x03A00000),
              (0x03CB91BE, 0x03CB921C, -0x03A00000),
              (0x03CB994C, 0x03CB9994, -0x03A00000),
              (0x03CC88A4, 0x03CC8A5C, -0x03A00000),
              (0x03CDB39C, 0x03CDB3AC, -0x03A00000),
              (0x03CDB0BC, 0x03CDB0CC, -0x03A00000),
              (0x03CDB0DC, 0x03CDB0EC, -0x03A00000),
              (0x03CDB44C, 0x03CDB46C, -0x03A00000),
              (0x03CDB76C, 0x03CDB77C, -0x03A00000),
              (0x03CDB78C, 0x03CDB79C, -0x03A00000),
              (0x030E336C, 0x030E3384, 0x45ABD0-0x03000000),
              (0x142EA, 0x142F8, 0x507188),
              (0x146A6, 0x146B4, 0x507188),
              (0x149E4, 0x149E8, 0x507188),
              (0x16558, 0x16590, 0x507188),
              (0x1663C, 0x16668, 0x507188),
              (0x14ABC, 0x14BAC, 0x507188),
              (0x14C1C, 0x14C62, 0x507188),
              (0x13080, 0x13214, 0x507188),
              (0x1343C, 0x13454, 0x507188),
              (0x137EE, 0x1381C, 0x507188),
              (0x138D8, 0x13914, 0x507188),
              (0x1610E, 0x1615A, 0x507188),
              (0x16420, 0x16454, 0x507188),
              (0x16D88, 0x16D98, 0x507188),
              (0xC674, 0xC6A4, 0x507188),
              (0xC6A4, 0xCCB8, 0x507188),
              (0x2EDE8, 0x2EDF8, 0x507188),
              (0x16D5E, 0x16D62, 0x507188),
              (0x16D9A, 0x16DA0, 0x507188),
              (0x2F338, 0x2F348, 0x507188),
              (0x2E174, 0x2E200, 0x507188),
              (0x5724, 0x5754, 0x507188),
              (0x5808, 0x64B8, 0x507188))

    def __init__(self, machine, guard):
        self.machine, self.guard = machine, guard
        self.copies = self.blocks = self.owners = None
        self.parameters = None
        self.parameter_reservations = 0
        self.history = ()
        self.history_start = 0
        self.configuration_buffer = self.configuration = None
        self.configuration_paired = False
        self.configuration_reservations = 0
        self.copy_generations = self.block_generation = 0
        self.pending = self.inflight = None
        self.reserved = self.completed = 0
        self.hooks = [machine._code_hook(self.observe_copies, 0x03CB921A),
                      machine._code_hook(self.observe_blocks, 0x03CC892C),
                      machine._code_hook(self.observe_parameters, 0x1658E),
                      machine._code_hook(self.observe_configuration_buffer, 0x03CC0394),
                      machine._code_hook(self.observe_configuration, 0x1381A),
                      machine._code_hook(self.observe_configuration_template, 0x16158),
                      machine._code_hook(self.observe_queue, 0x130C6)]

    @staticmethod
    def _bounds(pointers, lengths):
        return (type(pointers) is tuple and len(pointers) == len(lengths)
                and all(type(p) is int and p & 3 == 0 and 0x03000000 <= p <= 0x03200000-n
                        for p, n in zip(pointers, lengths))
                and all(p+n <= q or q+k <= p for i,(p,n) in enumerate(zip(pointers,lengths))
                        for q,k in tuple(zip(pointers,lengths))[i+1:]))

    def _code(self, *, retired=()):
        for start, end, delta in unretired_code_ranges(self.RANGES, retired):
            if self.machine.read(start, end-start) != self.machine.firmware.data[start+delta:end+delta]:
                raise Trap(f'OT715 virtual RF original transport changed at {start:#010x}')

    def _retired_history_ranges(self):
        """Only fully completed RF history can outlive committed power removal."""
        shutdown = getattr(self.guard, 'shutdown', None)
        if shutdown is None or shutdown.powered_off is False:
            return ()
        retired = shutdown.retired_code_ranges()
        if (self.copy_generations != 1 or self.block_generation != 1
                or self.parameter_reservations != 1 or self.configuration_reservations != 1
                or self.configuration_paired is not True or self.reserved != 5 or self.completed != 5
                or self.pending is not None or self.inflight is not None
                or type(self.history) is not tuple
                or tuple(item[2] for item in self.history if type(item) is tuple and len(item) == 5) !=
                   (self.PACKET, self.BLOCK_PACKETS[0], self.BLOCK_PACKETS[1],
                    self.PARAMETER_PACKET, self.CONFIGURATION_PACKET)):
            raise Trap('OT715 virtual RF terminal retirement has unfinished transport history')
        return retired

    def _owners(self):
        from .factory_resources import SYNTHETIC_BASE
        m = self.machine
        handles = tuple(int.from_bytes(m.read(0x030986B4+2*i, 2), 'little') for i in range(3))
        if len(set(handles)) != 3 or any(not 0 <= h < 50 for h in handles):
            raise Trap('OT715 virtual RF calibration requires its three native resource owners')
        for handle, tag in zip(handles, (0x20, 0x21, 0x22)):
            data = m.read(0x0308432C+16*handle, 16)
            base, index = (int.from_bytes(data[n:n+4], 'little') for n in (4, 8))
            expected = ((SYNTHETIC_BASE+RADIO_NODE_OFFSETS[tag]+4, RADIO_METADATA[tag][0]+10)
                        if tag != 0x22 else (0x03AF316C, 0x03F0C17E))
            if (int.from_bytes(data[:2], 'little') != tag or (base,index) != expected
                    or data[12] == 0 or data[13] != 0):
                raise Trap('OT715 virtual RF native owner descriptor, index or reference changed')
        return handles

    def _field(self, index, tag=0x21):
        from .factory_resources import SYNTHETIC_BASE
        return SYNTHETIC_BASE+RADIO_NODE_OFFSETS[tag]+4+RADIO_INDICES[tag][index]

    def _parameter_shape(self, *, live=False):
        token = self.parameters
        if (type(token) is not tuple or len(token) != 3
                or type(token[0]) is not int or token[0] != self.copy_generations
                or type(token[1]) is not tuple or token[1] != self.owners
                or any(type(h) is not int for h in token[1])
                or type(token[2]) is not tuple or token[2] != self.PARAMETER_INPUTS
                or any(type(n) is not int for n in token[2])):
            raise Trap('OT715 virtual RF parameter packet lacks its retained native callback')
        if live:
            m = self.machine
            inputs = tuple(m.read(p,1)[0] for p in (0x030959E1,0x030959DE,0x030959DD,0x030959DC))
            if (inputs != token[2] or m.u32(0x03097720) != self._field(8,0x20)
                    or m.read(self._field(8,0x20),2) != b'\0\0'
                    or m.read(self.PARAMETER_SOURCE,4) != b'\xfe\x02\x11\x0a'):
                raise Trap('OT715 virtual RF parameter source or zero-2008 branch changed')

    def observe_parameters(self, uc, address, size, data):
        # Original 16558 enqueues template4A5 and packs the four masked bytes.
        # Observe AFTER STRH, before its POP and the native callback decrement.
        m, cpu = self.machine, self.machine.cpu
        self._code()
        m.factory_fallback.radio_resources.validate(copied=True)
        if (self.copies is None or self.blocks is None or self._owners() != self.owners
                or self.parameters is not None or cpu.cpsr & 0x3F != 0x33
                or (cpu.reg(0),cpu.reg(1),cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7)) !=
                   (self.PARAMETER_SOURCE,0x0A11,0x03093994,0x03093995,0x03093DAC,0x03093DA8)
                or cpu.reg(13) & 3 or m.u32(cpu.reg(13)+4) != 0x03CC8A15
                or m.u32(cpu.reg(13)+12) != 0x03CB8CF9
                or m.read(0x03093994,2) != b'\x05\x01'
                or m.read(0x0309396C,24) != b''.join(p.to_bytes(4,'little') for p in self.CALLBACKS)):
            raise Trap('OT715 virtual RF parameters require their exact final native group-one callback')
        self.parameters = (self.copy_generations,self.owners,self.PARAMETER_INPUTS)
        self._parameter_shape(live=True)
        m.trace('dsp','radio_parameters_packed',packet=list(self.PARAMETER_PACKET),
                generation=self.copy_generations,source=self.PARAMETER_SOURCE,
                confidence='original masked parameter packing; virtual2008-zero TX-only policy')

    def _configuration_buffer_shape(self, *, live=False):
        value = self.configuration_buffer
        if (type(value) is not tuple or len(value) != 3 or type(value[0]) is not int
                or value[0] != self.copy_generations or type(value[2]) is not int
                or value[2] != self.CONFIGURATION_BUFFER_SIZE
                or not self._bounds((value[1],),(value[2],))
                or live and self.machine.u32(0x03094808) != value[1]):
            raise Trap('OT715 virtual RF native configuration buffer extent changed')

    def _calibration_history(self):
        self._code()
        self._parameter_shape()
        self._history_shape()
        return (self.copy_generations == self.block_generation == 1
                and self.parameter_reservations == 1 and self.reserved == self.completed == 4
                and tuple(item[2] for item in self.history) ==
                    (self.PACKET,self.BLOCK_PACKETS[0],self.BLOCK_PACKETS[1],self.PARAMETER_PACKET)
                and self.history[0][1][-1][0] == self.copies[0])

    def observe_configuration_buffer(self, uc, address, size, data):
        m,cpu = self.machine,self.machine.cpu
        if (not self._calibration_history() or self.configuration_buffer is not None
                or self._owners() != self.owners or cpu.cpsr & 0x3F != 0x33 or cpu.reg(0) != 0):
            raise Trap('OT715 virtual RF configuration buffer lacks its original4D6 allocation return')
        self.configuration_buffer = (self.copy_generations,m.u32(0x03094808),self.CONFIGURATION_BUFFER_SIZE)
        self._configuration_buffer_shape(live=True)

    def _configuration_shape(self, *, live=False, paired=True):
        m,value = self.machine,self.configuration
        self._configuration_buffer_shape(live=live)
        if (type(value) is not tuple or len(value) != 5 or type(value[0]) is not int
                or value[0] != self.copy_generations or type(value[1]) is not tuple
                or value[1] != self.owners or any(type(h) is not int for h in value[1])
                or type(value[2]) is not int or value[2] & 3 or not 0 <= value[2] <= 0x03200000-40
                or type(value[3]) is not bytes or value[3] != self.CONFIGURATION_FRAME
                or type(value[4]) is not int or not 0 <= value[4] <= 255
                or paired and not self.configuration_paired):
            raise Trap('OT715 virtual RF configuration lacks its retained paired native callback')
        if live and (m.u32(0x03098630) != self._field(0x17)
                or m.u32(0x030959D8) != self._field(9,0x20)
                or m.read(self._field(0x17),1) != b'\0'
                or m.read(self._field(9,0x20),4) != bytes(4)
                or m.read(0x03094804,1) != b'\0'
                or m.read(self.CONFIGURATION_SOURCE,4) != b'\x31\x02\0\0'):
            raise Trap('OT715 virtual RF configuration field, zero flag or source changed')

    def observe_configuration(self, uc, address, size, data):
        from .dsp_boot_stream import RADIO_AFTER_WAKE
        m,cpu,box = self.machine,self.machine.cpu,self.machine.dsp_mailbox
        self._code()
        m.factory_fallback.radio_resources.validate(copied=True)
        stack = cpu.reg(13)
        if (not self._calibration_history() or self.configuration is not None
                or self._owners() != self.owners or cpu.cpsr & 0x3F != 0x33
                or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7)) !=
                   (self.CONFIGURATION_SOURCE,0,0,0x03094850,0x03093E7C,0x03093E78,0x03094804)
                or stack & 3 or m.u32(stack) != 0x03094804 or m.u32(stack+4) != 0x03CC0347
                or box.activation_batch != RADIO_AFTER_WAKE or box.activation_completions != 1
                or box.boot_stream_completions or self.guard.sound_endpoint.started
                or m.u32(0x03093968) != 0x03CC02E3
                or m.read(0x03094F9C,1) != b'\0' or m.read(0x03093965,1) != b'\2'
                or not m.frame_timer.service_snapshot_open):
            raise Trap('OT715 virtual RF configuration requires its exact original first frame callback')
        self.configuration = (self.copy_generations,self.owners,stack,m.read(stack+8,24),m.read(0x03093E78,1)[0])
        self._configuration_shape(live=True,paired=False)

    def observe_configuration_template(self, uc, address, size, data):
        m,cpu = self.machine,self.machine.cpu
        self._code()
        self._configuration_shape(live=True,paired=False)
        stack = cpu.reg(13)
        if (self.configuration_paired or self._owners() != self.owners or cpu.cpsr & 0x3F != 0x33
                or stack != self.configuration[2]-8 or m.u32(stack) != 0x03094850
                or m.u32(stack+4) != 0x03CCA2DF or m.u32(stack+12) != 0x03CC0387
                or m.read(stack+16,24) != self.configuration[3]
                or (cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7)) !=
                   (0x030959D8,0x03093E7C,0x03093E78,0x03094804)
                or m.u32(0x03093E7C+4*(self.configuration[4]&7)) != 0x03CC02B9):
            raise Trap('OT715 virtual RF zero-length template requires its paired original callback and ring owner')
        self.configuration_paired = True
        m.trace('dsp','radio_configuration_queued',packet=list(self.CONFIGURATION_PACKET),
                generation=self.copy_generations,buffer=self.configuration_buffer,
                confidence='original populated2117/2009 TX; physical RF effects unknown; noRX')

    def _copy_shape(self):
        m = self.machine
        if not self._bounds(self.copies, (2,2,2)):
            raise Trap('OT715 virtual RF copied calibration extents changed')
        if (tuple(m.u32(p) for p in self.SOURCE_SLOTS) != tuple(self._field(i) for i in (0,4,8))
                or tuple(m.u32(p) for p in self.COPY_SLOTS) != self.copies
                or any(m.read(p, 2) != b'\x00\x01' for p in self.copies)):
            raise Trap('OT715 virtual RF calibration source, copied header or cache changed')

    def _block_shape(self):
        m = self.machine
        sizes = tuple(2*len(p) for p in self.BLOCK_PACKETS)
        if not self._bounds(self.blocks, sizes):
            raise Trap('OT715 virtual RF native block extents changed')
        if (tuple(m.u32(p) for p in self.BLOCK_SLOTS) != self.blocks
                or (m.u32(0x030939B0), m.u32(0x030939B4)) != (self._field(2),self._field(6))
                or any(m.read(p,2*len(packet)) != b''.join(w.to_bytes(2,'little') for w in packet)
                       for p,packet in zip(self.blocks,self.BLOCK_PACKETS))):
            raise Trap('OT715 virtual RF original block cache or coefficients changed')

    def observe_copies(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        m.factory_fallback.radio_resources.validate(copied=True)
        self._code()
        owners = self._owners()
        copies = tuple(m.u32(p) for p in self.COPY_SLOTS)
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(0) != 0 or cpu.reg(4) != 0x03093F44
                or cpu.reg(1) != 0x0309866C or cpu.reg(5) != 0x03093D68
                or (cpu.reg(6),cpu.reg(7)) != (1,1)
                or cpu.reg(13) & 3 or m.u32(cpu.reg(13)+8) != 1):
            raise Trap('OT715 virtual RF header copies require their original allocation/copy return')
        if self.pending is not None or self.inflight is not None:
            raise Trap('OT715 virtual RF calibration replaced during an owned transfer')
        self.copies, self.owners = copies, owners
        self._copy_shape()
        self.blocks = None
        self.parameters = None
        self.parameter_reservations = 0
        self.history = ()
        self.history_start = self.completed
        self.configuration_buffer = self.configuration = None
        self.configuration_paired = False
        self.configuration_reservations = 0
        self.block_generation = 0
        self.copy_generations += 1
        m.trace('dsp', 'radio_calibration_copied', copies=list(copies),
                generation=self.copy_generations, coefficient_words=0,
                confidence='virtual header-only policy; physical command identity unknown')

    def observe_blocks(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        self._code()
        m.factory_fallback.radio_resources.validate(copied=True)
        if (self.copies is None or self._owners() != self.owners
                or cpu.cpsr & 0x3F != 0x33 or cpu.reg(0) != 0 or cpu.reg(4) != 1
                or cpu.reg(5) != 0x030959BC or cpu.reg(6) != 0x030939B4
                or cpu.reg(7) != 0x030939B0):
            raise Trap('OT715 virtual RF blocks require their original allocation/copy return')
        self.blocks = tuple(m.u32(p) for p in self.BLOCK_SLOTS)
        self._block_shape()
        self.block_generation = self.copy_generations
        m.trace('dsp', 'radio_coefficient_blocks_copied', blocks=list(self.blocks),
                generation=self.block_generation,
                confidence='native ROM headers and copies; virtual zero coefficients')

    def _entries(self, packet, last=None):
        if packet == self.PARAMETER_PACKET:
            self._parameter_shape()
            return ((self.PARAMETER_SOURCE,2),)
        if packet == self.CONFIGURATION_PACKET:
            self._configuration_shape()
            return ((self.CONFIGURATION_SOURCE,2),(self._field(9,0x20),0))
        if packet == self.PACKET:
            if last not in self.copies:
                raise Trap('OT715 virtual RF descriptor has no pinned copied list')
            return ((0x03097922,1),(self._field(0x1B),0),(self._field(0x1C),0),(last,1))
        if self.blocks is None or packet not in self.BLOCK_PACKETS:
            raise Trap('OT715 virtual RF descriptor has no pinned coefficient block')
        index = self.BLOCK_PACKETS.index(packet)
        return ((self.blocks[index],len(packet)),)

    def observe_queue(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        count, words = m.read(0x0309813C,2)
        if self.copies is None or count not in (1,2,4):
            return
        cursor = m.read(0x0309861C,1)[0]
        if cursor > 12 or count+cursor > 13:
            raise Trap('OT715 virtual RF native descriptor cursor is outside its queue')
        entries = tuple((m.u32(0x03098140+8*(cursor+i)),m.read(0x03098144+8*(cursor+i),1)[0]) for i in range(count))
        source = entries[-1][0]
        if count == 4 and source in self.copies:
            packet = self.PACKET
            self._copy_shape()
        elif count == 1 and self.blocks is not None and source in self.blocks:
            packet = self.BLOCK_PACKETS[self.blocks.index(source)]
            self._block_shape()
        elif count == 1 and source == self.PARAMETER_SOURCE:
            packet = self.PARAMETER_PACKET
            if self.parameter_reservations:
                raise Trap('OT715 virtual RF final parameter callback was already reserved')
            self._parameter_shape(live=True)
        elif count == 2 and entries[0][0] == self.CONFIGURATION_SOURCE and source == self._field(9,0x20):
            packet = self.CONFIGURATION_PACKET
            if self.configuration_reservations:
                raise Trap('OT715 virtual RF configuration callback was already reserved')
            self._configuration_shape(live=True)
        else:
            return  # Other native commands remain independently guarded.
        self._code()
        m.factory_fallback.radio_resources.validate(copied=True)
        if (self._owners() != self.owners or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(6) != 0x0309813C or cpu.reg(1) != len(packet)
                or words != len(packet) or entries != self._entries(packet,source)
                or self.pending is not None):
            raise Trap('OT715 virtual RF calibration lacks its exact original descriptor queue')
        self.pending = (self.copy_generations,entries,packet,cursor,self.owners)

    def handles(self, packet):
        packet = tuple(packet)
        return (all(type(w) is int and 0 <= w <= 0xFFFF for w in packet)
                and (packet in (self.PACKET,self.PARAMETER_PACKET,self.CONFIGURATION_PACKET) or packet in self.BLOCK_PACKETS))

    def command_count(self, packet):
        return self.COMMAND_COUNT if tuple(packet) == self.PACKET else 2 if tuple(packet) == self.CONFIGURATION_PACKET else 1

    def _pending_shape(self, pending, packet):
        if (type(pending) is not tuple or len(pending) != 5 or type(pending[0]) is not int
                or pending[0] != self.copy_generations or type(pending[1]) is not tuple
                or type(pending[2]) is not tuple or pending[2] != packet
                or type(pending[3]) is not int or not 0 <= pending[3] <= 12
                or type(pending[4]) is not tuple or pending[4] != self.owners
                or any(type(h) is not int for h in pending[4])
                or any(type(w) is not int or not 0 <= w <= 0xFFFF for w in pending[2])):
            raise Trap('OT715 virtual RF retained generation or descriptor type changed')
        entries = pending[1]
        if any(type(e) is not tuple or len(e) != 2 or any(type(n) is not int for n in e) for e in entries):
            raise Trap('OT715 virtual RF retained descriptor fields changed')
        if not entries or pending[3]+len(entries) > 13 or entries != self._entries(packet,entries[-1][0]):
            raise Trap('OT715 virtual RF retained descriptor sources, order or lengths changed')
        return entries

    def _sources(self, entries, packet):
        addresses = tuple(p+2*i for p,n in entries for i in range(n))
        return dict(enumerate(zip(addresses,packet)))

    def validate(self, packet, sources):
        packet = tuple(packet)
        self._code()
        if not self.handles(packet):
            raise Trap('OT715 virtual RF transport has an unsupported packet')
        if self.inflight is not None:
            if self.inflight[1] != packet:
                raise Trap('OT715 virtual RF transport reservation changed')
            self._pending_shape(self.inflight[0],packet)
            return True  # Native descriptors/allocations can be reused after reservation.
        m, cpu = self.machine, self.machine.cpu
        if self.pending is None:
            raise Trap('OT715 virtual RF transport has no original calibration publication')
        entries = self._pending_shape(self.pending,packet)
        if self._owners() != self.owners:
            raise Trap('OT715 virtual RF resource owner changed before publication')
        if packet == self.PACKET:
            self._copy_shape()
        elif packet == self.PARAMETER_PACKET:
            if self.parameter_reservations:
                raise Trap('OT715 virtual RF final parameter callback cannot be reused')
            self._parameter_shape(live=True)
        elif packet == self.CONFIGURATION_PACKET:
            if self.configuration_reservations:
                raise Trap('OT715 virtual RF configuration callback cannot be reused')
            self._configuration_shape(live=True)
        else:
            self._block_shape()
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(5) != len(packet) or cpu.reg(6) != 2*len(packet)
                or cpu.reg(13) & 3 or m.u32(cpu.reg(13)+20) != 0x63B5
                or not m.frame_timer.service_snapshot_open or sources != self._sources(entries,packet)):
            raise Trap('OT715 virtual RF transport lacks its original sources and command publication')
        return True

    def submitted(self, packet, sources):
        packet = tuple(packet)
        self.validate(packet,sources)
        if self.inflight is not None:
            raise Trap('OT715 virtual RF transport already reserved')
        if packet == self.PARAMETER_PACKET and self.parameter_reservations:
            raise Trap('OT715 virtual RF final parameter callback cannot be reused')
        if packet == self.CONFIGURATION_PACKET and self.configuration_reservations:
            raise Trap('OT715 virtual RF configuration callback cannot be reused')
        self.inflight = (self.pending,packet)
        self.pending = None
        self.reserved += 1
        if packet == self.PARAMETER_PACKET:
            self.parameter_reservations += 1
        elif packet == self.CONFIGURATION_PACKET:
            self.configuration_reservations += 1

    def finish(self, packet):
        if self.inflight is None or self.inflight[1] != tuple(packet):
            raise Trap('OT715 virtual RF transport completion has no matching reservation')
        self._code()
        self.history += (self.inflight[0],)
        self.inflight = None
        self.completed += 1

    def _history_shape(self):
        if (type(self.history) is not tuple or type(self.history_start) is not int
                or not 0 <= self.history_start <= self.completed
                or len(self.history) != self.completed-self.history_start):
            raise Trap('OT715 virtual RF completed source history changed')
        for item in self.history:
            if type(item) is not tuple or len(item) != 5 or not self.handles(item[2]):
                raise Trap('OT715 virtual RF completed packet history changed')
            self._pending_shape(item,item[2])

    def calibration_activation(self):
        """The exact first RF prelude can wake DSP before any audio START.

        14122 sets the native awake flag; subsequent radio activation omits
        another013A. This proof does not invent an audio request or RX status.
        """
        from .dsp_boot_stream import RADIO_AFTER_WAKE
        m, guard, box = self.machine, self.guard, self.machine.dsp_mailbox
        if (self.copies is None or self.copy_generations != 1
                or self.block_generation != 1 or self.parameter_reservations != 1
                or self.reserved != 4 or self.completed != 4
                or self.pending is not None or self.inflight is not None):
            return False
        self._code()
        self._parameter_shape()
        self._history_shape()
        # These expected bytes are derived anew from immutable module ranges,
        # never from the serialized activation_code authorization cache.
        from .dsp_guard import DspMailboxGuard
        from .dsp_boot_stream import validate_wake_code
        validate_wake_code(guard)
        for start,end,delta in DspMailboxGuard.ACTIVATION_RANGES:
            if m.read(start,end-start) != m.firmware.data[start+delta:end+delta]:
                raise Trap('OT715 calibration-origin activation original code changed')
        if (tuple(item[2] for item in self.history) !=
                (self.PACKET,self.BLOCK_PACKETS[0],self.BLOCK_PACKETS[1],self.PARAMETER_PACKET)
                or self.history[0][1][-1][0] != self.copies[0]):
            return False
        # Delayed TX retains the accepted origin, while native flags/queues
        # can advance. Code, exact source history and generation remain bound.
        origin = getattr(guard,'activation_calibration_generation',None)
        if guard.activation_inflight is not None:
            return (type(origin) is int and origin == self.copy_generations
                    and type(guard.activation_inflight) is tuple and len(guard.activation_inflight) == 2
                    and type(guard.activation_inflight[1]) is int
                    and guard.activation_inflight[1] == guard.activation_consumed
                    and guard.activation_inflight[0] == RADIO_AFTER_WAKE)
        endpoint = guard.sound_endpoint
        return (origin is None and box.activation_completions == 0 and box.activation_batch is None
                and box.boot_stream_completions == 0 and box.boot_stream_batch is None
                and guard.boot_stream_consumed == 0 and guard.boot_stream_inflight is None
                and not endpoint.started and endpoint.request_id is None
                and not endpoint.payload and endpoint.packets == endpoint.completions == endpoint.acknowledgements == 0
                and box.resource_setup == box.RESOURCE_SETUP[1:] and box.selector == 6
                and box.audio_setup == (0x8300,0) and box.sound_parameter == 0xE100
                and box.stream_control is None and box.stream_control_completions == 0
                and box.stream_data_completions == 0 and box.stream_stop_completions == 0
                and box.stream_release_completions == 0
                and m.read(0x03093996,1) == b'\1'
                and m.read(0x03094F9A,1) == b'\1' and m.read(0x03094F9E,1) == b'\0'
                and m.read(0x03094FA4,2) == b'\0\1' and m.read(0x0307EB6C,1) == b'\1'
                and m.read(0x03098714,2) == b'\0\0')

    def calibration_start(self, *, retained=False):
        """Original startup START after the populated RF frame continuation.

        Retain the five completed publications and native callback token after
        RF source allocations have been freed. This replaces only the older
        null-resource/13-word activation history, never the shared START checks.
        """
        from .dsp_boot_stream import RADIO_AFTER_WAKE
        from .dsp_guard import DspMailboxGuard
        m,box = self.machine,self.machine.dsp_mailbox
        if (self.copies is None or self.copy_generations != 1 or self.block_generation != 1
                or self.parameter_reservations != 1 or self.configuration_reservations != 1
                or not self.configuration_paired or self.reserved != 5 or self.completed != 5
                or self.pending is not None or self.inflight is not None
                or box.activation_batch != RADIO_AFTER_WAKE or box.activation_completions != 1):
            return False
        retired = self._retired_history_ranges() if retained else ()
        self._code(retired=retired)
        self._parameter_shape()
        self._configuration_shape()
        self._history_shape()
        for start,end,delta in unretired_code_ranges(DspMailboxGuard.BOOT_STREAM_RANGES, retired):
            if m.read(start,end-start) != m.firmware.data[start+delta:end+delta]:
                raise Trap('OT715 calibration-origin START original code changed')
        if (tuple(item[2] for item in self.history) !=
                (self.PACKET,self.BLOCK_PACKETS[0],self.BLOCK_PACKETS[1],
                 self.PARAMETER_PACKET,self.CONFIGURATION_PACKET)
                or self.history[0][1][-1][0] != self.copies[0]):
            return False
        sleep = m.offline_dsp_sleep
        if sleep is None or (sleep.config_omissions,sleep.template_omissions) != (0,0):
            return False
        if retained:
            return True
        if self.guard.boot_stream_inflight is None:
            endpoint = self.guard.sound_endpoint
            return (not endpoint.started and endpoint.request_id is None and not endpoint.payload
                    and endpoint.packets == endpoint.completions == endpoint.acknowledgements == 0
                    and box.stream_control is None and box.stream_control_completions == 0
                    and box.stream_data_completions == box.stream_stop_completions == box.stream_release_completions == 0)
        return self.guard.boot_stream_inflight == self.guard.BOOT_STREAM_BATCH

    def validate_state(self):
        def malformed():
            raise ValueError('Saved OT715 virtual RF transport ownership is malformed')
        if (any(type(n) is not int or n < 0 for n in
                (self.copy_generations,self.block_generation,self.parameter_reservations,
                 self.configuration_reservations,self.history_start,self.reserved,self.completed))
                or self.parameter_reservations > 1 or self.parameter_reservations > self.reserved
                or self.configuration_reservations > 1 or self.configuration_reservations > self.reserved
                or type(self.configuration_paired) is not bool
                or self.completed > self.reserved
                or self.reserved-self.completed != int(self.inflight is not None)
                or self.pending is not None and self.inflight is not None
                or (self.copies is None) != (self.copy_generations == 0)
                or (self.blocks is None) != (self.block_generation == 0)):
            malformed()
        if self.copies is None:
            if (self.pending is not None or self.inflight is not None or self.owners is not None
                    or self.blocks is not None or self.parameters is not None
                    or self.configuration_buffer is not None or self.configuration is not None
                    or self.configuration_paired or self.configuration_reservations
                    or self.reserved or self.completed or self.history != () or self.history_start != 0):
                malformed()
            if getattr(self.guard,'activation_calibration_generation',None) is not None:
                malformed()
            return  # Preboot copied code and RF owners do not exist yet.
        if (not self._bounds(self.copies,(2,2,2)) or type(self.owners) is not tuple
                or len(self.owners) != 3 or any(type(h) is not int or not 0 <= h < 50 for h in self.owners)
                or len(set(self.owners)) != 3
                or self.blocks is not None and (self.block_generation != self.copy_generations
                    or not self._bounds(self.blocks,tuple(2*len(p) for p in self.BLOCK_PACKETS)))):
            malformed()
        self._code(retired=self._retired_history_ranges())
        self._history_shape()
        if self.parameters is not None:
            if self.blocks is None:
                malformed()
            self._parameter_shape()
        elif self.parameter_reservations:
            malformed()
        if self.configuration_buffer is not None:
            self._configuration_buffer_shape()
        if self.configuration is not None:
            self._configuration_shape(paired=False)
        elif self.configuration_paired or self.configuration_reservations:
            malformed()
        if self.pending is not None:
            if type(self.pending) is not tuple or len(self.pending) != 5:
                malformed()
            if self._owners() != self.owners:
                malformed()
            self._copy_shape()
            self._pending_shape(self.pending,self.pending[2])
            if self.pending[2] == self.PARAMETER_PACKET:
                if self.parameter_reservations:
                    malformed()
                self._parameter_shape(live=True)
            elif self.pending[2] == self.CONFIGURATION_PACKET:
                if self.configuration_reservations:
                    malformed()
                self._configuration_shape(live=True)
            elif self.pending[2] != self.PACKET:
                self._block_shape()
        box = self.machine.dsp_mailbox
        if (type(box.ticks) is not int or box.ticks < 0
                or type(box.sequence) is not int or not 0 <= box.sequence <= 255
                or type(box.reply_ticks) is not int or box.reply_ticks <= 0):
            malformed()
        for candidate in (box.packet,box.active):
            if (candidate is not None and tuple(candidate) in (self.PACKET,self.PARAMETER_PACKET,self.CONFIGURATION_PACKET)+self.BLOCK_PACKETS
                    and not self.handles(candidate)):
                malformed()
        if self.inflight is not None:
            if type(self.inflight) is not tuple or len(self.inflight) != 2:
                malformed()
            if box.reply_ticks != self.TX_TICKS:
                malformed()
            pending,packet = self.inflight
            if type(packet) is not tuple or not self.handles(packet):
                malformed()
            entries = self._pending_shape(pending,packet)
            if packet == self.PARAMETER_PACKET and self.parameter_reservations != 1:
                malformed()
            if packet == self.CONFIGURATION_PACKET and self.configuration_reservations != 1:
                malformed()
            if (box.reply is not None or box.reply_request is not None or box.reply_reads
                    or box.staged != dict(enumerate(packet))
                    or type(box.staged) is not dict or any(type(i) is not int or type(w) is not int
                                                         for i,w in box.staged.items())
                    or type(self.guard.transmitted_words) is not dict
                    or any(type(i) is not int or type(pair) is not tuple or len(pair) != 2
                           or any(type(n) is not int for n in pair)
                           for i,pair in self.guard.transmitted_words.items())
                    or self.guard.transmitted_words != self._sources(entries,packet)):
                malformed()
            if box.packet == packet:
                if (box.active is not None or box.due is not None
                        or box.header != len(packet)<<8 | box.sequence):
                    malformed()
            elif (box.active != packet or box.packet is not None or type(box.due) is not int
                    or not box.ticks <= box.due <= box.ticks+box.reply_ticks
                    or box.control != 0x100 | self.command_count(packet)
                    or box.header != len(packet)<<8 | ((box.sequence-1)&255)):
                malformed()
        elif self.handles(box.packet or ()) or self.handles(box.active or ()):
            malformed()
        origin = getattr(self.guard,'activation_calibration_generation',None)
        if origin is not None and (type(origin) is not int or not self.calibration_activation()):
            malformed()
        from .dsp_boot_stream import RADIO_AFTER_WAKE
        if (box.activation_batch == RADIO_AFTER_WAKE
                and (getattr(self.guard,'boot_stream_inflight',None) == box.BOOT_STREAM_BATCH
                     or box.boot_stream_batch == box.BOOT_STREAM_BATCH)
                and not self.calibration_start(retained=True)):
            malformed()

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()

    def snapshot(self):
        configuration = self.configuration
        if configuration is not None:
            configuration = (*configuration[:3],configuration[3].hex(),configuration[4])
        return dict(policy=RADIO_POLICY,copies=self.copies,copy_generations=self.copy_generations,
                    blocks=self.blocks,block_generation=self.block_generation,owners=self.owners,
                    parameters=self.parameters,
                    parameter_reservations=self.parameter_reservations,
                    history=self.history,history_start=self.history_start,
                    configuration_buffer=self.configuration_buffer,configuration=configuration,
                    configuration_paired=self.configuration_paired,configuration_reservations=self.configuration_reservations,
                    pending=self.pending,inflight=self.inflight,reserved=self.reserved,completed=self.completed,
                    confidence='native RF transport; virtual coefficients; physical effects unknown')
