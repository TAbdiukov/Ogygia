"""Bounded native startup configuration and virtual unavailable port input.

The physical peripheral is unidentified. The status input below deliberately
selects the original firmware's failure branch; it supplies no ready bit, reply,
command acknowledgement, transfer completion or interrupt.
"""
from hashlib import sha256
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-external-port-unavailable-and-owned-config-v2'
CONTROL, FIELD, STATUS = 0x0600E800, 0x0600E810, 0x02000000
READ_SITES = {FIELD: 0x03B24E1E, CONTROL: 0x03B24E2A}
WRITE_SITES = {FIELD: 0x03B24E28, CONTROL: 0x03B24E34}
CONFIG_LR, STATUS_PC, STATUS_LR = 0x03B24E1D, 0x03BBA1E6, 0x03B24E6B
CALLER_LR, FRAME_SIZE = 0x03B48C5B, 0x18
CODE_SPANS = ((0x03B24D56, 0xB24D56, 0x164),
              (0x03B24FA0, 0xB24FA0, 0x58),
              (0x03B48C42, 0xB48C42, 0x1C),
              (0x03BBA1E2, 0xBBA1E2, 0x12))
STAGES = ('reset', 'field-read', 'field-written', 'control-read',
          'configured', 'unavailable', 'available')


class ExternalPort:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Excluded host-only immutable-image identity cache.
        # Explicit virtual reset values, never recovered physical reset values.
        self.configuration = {FIELD: 0, CONTROL: 0}
        self.stage = 'reset'
        self.owner_sp = None
        self.probe_count = 0

    @staticmethod
    def handles(address):
        return address in (FIELD, CONTROL, STATUS)

    def _fail(self, reason):
        raise Trap(f'OT756 external port: {reason}; {self.machine.context()}')

    def _ram_frame(self, sp):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        end = sp+FRAME_SIZE if type(sp) is int else -1
        return (type(sp) is int and not sp & 3
                and any(start <= sp and end <= limit for start, limit in
                        ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= sp and end <= region.base+region.size
                        and 'w' in region.permissions for region in self.machine.memory.descriptors)
                and not any(sp < start+size and start < end for start, _, size in COPY_RANGES))

    def _image_code(self):
        firmware = getattr(self.machine, 'firmware', None)
        data, raw = getattr(firmware, 'data', None), getattr(firmware, 'file_data', None)
        immutable = (type(firmware) is FirmwareImage and type(data) is bytes
                     and type(raw) is bytes and data is raw)
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or firmware is not cached[0] or data is not cached[1]
                or raw is not cached[2] or immutable is not cached[3]):
            self._fail('image object/raw backing identity changed')
        # Actual raw bytes, not a claimed property, establish image identity.
        # Only the exact canonical immutable backing may reuse that proof.
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(firmware) is FirmwareImage and type(data) is bytes
                        and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256
                    or data is not raw and data != raw
                    or not immutable and getattr(firmware, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported image identity/raw bytes')
            self.firmware = (firmware, data, raw, immutable)
        for address, offset, size in CODE_SPANS:
            original = data[offset:offset+size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original initializer/caller/helper/literal identity at {address:#x}')

    def _frame(self, sp):
        return (self._ram_frame(sp)
                and int.from_bytes(self.machine.read(sp+0x14, 4), 'little') == CALLER_LR)

    def _context(self, address, width, *, write=False, value=None):
        context = self.machine.context()
        status = address == STATUS
        site = STATUS_PC if status else (WRITE_SITES if write else READ_SITES)[address]
        expected_lr = STATUS_LR if status else CONFIG_LR
        board = self.machine.board
        if (width != 2 or context['pc'] != site or context['lr'] != expected_lr
                or context['state'] != 'Thumb' or context['mode'] != 0x13
                or getattr(board, 'external_port', None) is not self or board.machine is not self.machine):
            self._fail(f'unsupported startup context {address:#010x} width={width} value={value!r}')
        self._image_code()
        sp = context['sp']
        if (not self._frame(sp) or self.owner_sp is not None and self.owner_sp != sp
                or self.machine.cpu.reg(0) != (STATUS if status else CONTROL)
                or self.machine.cpu.reg(4) != (0x06008020 if status else 0)
                or self.machine.cpu.reg(5) != 0 or self.machine.cpu.reg(6) != 0x400
                or self.machine.cpu.reg(7) != 0x0315F6B0
                or not board.interrupts.mask & (1 << 10)):
            self._fail('native initializer frame, registers, stack owner or source10 mask')
        return context

    def read(self, address, width):
        if address not in READ_SITES and address != STATUS:
            self._fail(f'unimplemented read {address:#010x} width={width}')
        context = self._context(address, width)
        if address == FIELD:
            if self.stage not in ('reset', 'field-read'):
                self._fail('field configuration read outside original RMW sequence')
            self.owner_sp = context['sp']
            self.stage = 'field-read'
            return self.configuration[FIELD]
        if address == CONTROL:
            if self.stage not in ('field-written', 'control-read'):
                self._fail('control configuration read before field RMW')
            self.stage = 'control-read'
            return self.configuration[CONTROL]
        # This virtual input is independent of the stored configuration. Its
        # only supported consumer executes the original error11001020 branch.
        if (self.stage not in ('configured', 'unavailable')
                or self.configuration != {FIELD: 0x2000, CONTROL: 0x80}
                or self.machine.board.configuration.get(0x0600801C) != 7
                or self.machine.board.configuration.get(0x06008030) != 0x8003):
            self._fail('unavailable probe lacks original configuration/pin prerequisites')
        if self.probe_count == 0xFFFFFFFF:
            self._fail('unavailable probe counter exhausted')
        if getattr(getattr(self.machine, 'profile', None), 'virtual_external_port', False):
            from .external_link import ExternalLink
            link = getattr(self.machine.board, 'external_link', None)
            if type(link) is not ExternalLink or link.machine is not self.machine:
                self._fail('available virtual policy has no owned external link')
            value = link.available_probe(self)
            self.probe_count += 1
            self.stage = 'available'
            return value
        self.probe_count += 1
        self.stage = 'unavailable'
        self.machine.trace('external_port', 'virtual_unavailable', policy=POLICY,
                           probe_count=self.probe_count, value=0, **context)
        return 0

    def write(self, address, width, value):
        if address not in WRITE_SITES:
            self._fail(f'unimplemented write {address:#010x} width={width} value={value!r}')
        self._context(address, width, write=True, value=value)
        expected_stage = 'field-read' if address == FIELD else 'control-read'
        expected = ((self.configuration[FIELD] & 0xC7FF) + 0x2000 if address == FIELD
                    else (self.configuration[CONTROL] & 0xFF7F) + 0x80)
        if (self.stage != expected_stage or type(value) is not int or value != expected
                or self.machine.cpu.reg(1) != value):
            self._fail('store does not match original owned configuration RMW')
        self.configuration[address] = value
        self.stage = 'field-written' if address == FIELD else 'configured'

    def channel_control(self,consumer,*,value=None):
        """Share E800 backing only with the exact later native BC88 lease."""
        from .channel_config import ChannelConfig
        if (type(consumer) is not ChannelConfig or consumer.machine is not self.machine
                or getattr(self.machine.board,'channel_config',None) is not consumer
                or self.machine.board.external_port is not self):
            self._fail('foreign consumer of shared E800 configuration')
        consumer._shared_control_guard(self,write=value is not None)
        if self.stage not in ('reset','unavailable','available'):
            self._fail('shared E800 configuration is still owned by an unfinished port route')
        old=self.configuration[CONTROL]
        if value is None:return old
        if (type(value) is not int or value!=old&0xDFFF
                or consumer.pending is None or consumer.pending['old']!=old):
            self._fail('shared E800 store differs from its captured native RMW')
        self.configuration[CONTROL]=value

    def validate_state(self):
        if set(vars(self)) != {'machine', 'firmware', 'configuration', 'stage', 'owner_sp', 'probe_count'}:
            raise ValueError('Invalid OT756 external port saved fields')
        values = self.configuration
        if (type(values) is not dict or set(values) != {FIELD, CONTROL}
                or any(type(value) is not int or not 0 <= value <= 0xFFFF for value in values.values())
                or type(self.stage) is not str or self.stage not in STAGES
                or type(self.probe_count) is not int or not 0 <= self.probe_count <= 0xFFFFFFFF
                or (self.stage in ('unavailable', 'available')) != bool(self.probe_count)
                or self.stage == 'available' and not getattr(getattr(self.machine, 'profile', None), 'virtual_external_port', False)):
            raise ValueError('Invalid OT756 external port configuration/stage/probe count')
        expected = ({FIELD: 0, CONTROL: 0} if self.stage in ('reset', 'field-read') else
                    {FIELD: 0x2000, CONTROL: 0} if self.stage in ('field-written', 'control-read') else
                    {FIELD: 0x2000, CONTROL: 0x80})
        # The separately owned native B27D2E/B27D3A pair sets only bit13
        # after the unavailable startup route. This is stored configuration,
        # not an availability, completion or interrupt input.
        if values != expected and not (self.stage in ('unavailable','available')
                and values=={FIELD:0x2000,CONTROL:0x2080}):
            raise ValueError('Invalid OT756 external port stage-specific configuration')
        if self.stage == 'reset':
            if values != {FIELD: 0, CONTROL: 0} or self.owner_sp is not None:
                raise ValueError('Invalid OT756 external port virtual reset values/owner')
            return
        if not self._ram_frame(self.owner_sp):
            raise ValueError('Invalid OT756 external port owned configuration fields')
        try:
            self._image_code()
        except Trap as error:
            raise ValueError('Invalid OT756 external port original code identity') from error
        # A successful unavailable probe is history, not ownership of the freed
        # native caller frame or pin settings after its function returns.
        if self.stage not in ('unavailable','available') and not self._frame(self.owner_sp):
            raise ValueError('Invalid OT756 external port live initializer frame')

    def summary(self):
        result = dict(policy=POLICY, stage=self.stage, configuration=dict(self.configuration),
                    owner_sp=self.owner_sp, probe_count=self.probe_count,
                    availability='virtual-unavailable; physical peripheral identity/absence UNKNOWN',
                    coverage='startup and owned post-A8 bit13 configuration; native failure input; commands, replies and IRQ10 unsupported')
        link = getattr(self.machine.board, 'external_link', None)
        if link is not None:
            result.update(availability='virtual available; physical peripheral identity UNKNOWN',
                          coverage='bounded native configuration and opt-in external-link transactions',
                          link=link.summary())
        return result
