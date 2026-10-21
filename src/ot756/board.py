"""Width-aware early board contracts, recovered from original reset stores.

Write acceptance here records configuration only. It does not manufacture
status, timer progress, IRQ completion or successful peripheral operations.
"""
from collections import deque
from phoneemu.errors import Trap
from .firmware import IMAGE_SHA256
from .external_port import ExternalPort
from . import external_port_completion
from . import a800_serial
from .channel_config import ChannelConfig
from . import channel_parameters
from .interrupt_setup import InterruptSetup
from .window_config import WindowConfig
from .aux_serial_config import AuxSerialConfig
from .card_channel_config import CardChannelConfig
from .free_counter_alarm import FreeCounterAlarm, SOURCE as ALARM_SOURCE, OWNER as ALARM_OWNER
from .frame_clock import Source1PeriodicClock, SOURCE as FRAME_SOURCE, OWNER as FRAME_OWNER
from .frame_snapshot import Source1FrameSnapshot
from .log_timestamp import LogFrameTimestamp
from .error_log_timestamp import ErrorLogFrameTimestamp
from .dsp_mailbox import DspMailbox
from . import mailbox_selector_gate
from .property_word import PropertyWordInput
from .deadline_timer import DeadlineTimerCounter18
from .queued_timer import QueuedTimerCounter
from .source0_timer import Source0TimerIRQ, SOURCE as QUEUED_SOURCE, OWNER as QUEUED_OWNER
from .frame_power import Source1PowerCommand
from .source1_sample import Source1Sample
from .interrupts import InterruptController
from .keypad import Keypad
from .lcd import LCDController
from .power import PowerControl
from .platform_services import E2Initialization, StartupSample
from .pwm import PwmConfig
from .serial_fifo import SerialFIFO
from .timers import Timers
from . import e000_config, pin810_config, card_pin_mode

# Binary reset 03C005AC..03C007C4 writes these halfword registers. Their
# downstream physical effects remain unknown; none is readable by default.
RESET_CONFIG = frozenset(
    [0x06002898, 0x0600289C, 0x060028D4, 0x060028D8, 0x0600300C]
    + [0x06002000 + offset for offset in
       (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48)]
    + [0x06008000 + offset for offset in
       (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52,
        128, 132, 136, 140, 144, 148, 160, 164, 168, 172, 176, 180, 184, 188)])
PLATFORM_CONFIG = {0x06000800: 0x03B4223C, 0x06000808: 0x03B4224C,
                   0x0600604C: 0x03B4225A}
CLOCK_COMMANDS = {0x06000010: 0x03BB904A, 0x06000014: 0x03BB9066}
CLOCK_CONFIG_READ_SITES = {0x06000004: frozenset((0x03B38C30, 0x03B2BD0E))}
CLOCK_CONFIG_WRITE_SITES = {0x06000000: frozenset((0x03B38C4C, 0x03B38C5C)),
                            0x06000004: frozenset((0x03B38C44, 0x03B2BD16))}
CLOCK_SELECTOR_SPANS = {0x03BBAEA4: (0x03BBAE9C, 0x1E),
                        0x03BBA1D6: (0x03BBA1D0, 0x12)}
CONFIG_READ_SITES = {0x06002024: frozenset((0x03BBA912, 0x03BBA936,
                                         0x03BBA94E, 0x03BBA966, 0x03BBA984))}
REVISION_SITES = frozenset((0x03B4A7B2, 0x03B46868))
PIN_MODE = 0x060080C0
PIN_READ_SITES = frozenset((0x03B4B900, 0x03B4B922))
PIN_WRITE_SITES = {0x03B4B90C: 6, 0x03B4B92E: 3}
WRITE_ONLY_PIN_SITES = {0x06008058: {
    0x03B48716: 3, 0x03BBAF7C: 3, 0x03BBAFA2: 3,
    0x00013BFC: 0x8003, 0x00013C3A: 3,
}}
# Native scatter copy: this entire wrapper includes the bus-base/mask literals.
# These are explicit source/destination extents, never a global address alias.
COPIED_PIN_START, COPIED_PIN_RAW, COPIED_PIN_SIZE = 0x13B8C, 0xFD30E8, 0xC4
WRITE_ONLY_PIN_GUARDS = (
    (0x03B48700, 0x03B48730, ((0x03B48700, 0x30), (0x03B48AF4, 0xC))),
    (0x03BBAF6C, 0x03BBAF82, ((0x03BBAF6C, 0x16), (0x03BBAF84, 8))),
    (0x03BBAF90, 0x03BBAFC4, ((0x03BBAF90, 0x34), (0x03BBAFC4, 0xC))),
)
POLICY = 'ot756-bounded-config-virtual-revision-clock-pin-v8'


class Board:
    def __init__(self, machine):
        self.machine = machine
        # Virtual initial bit8=0. Native B38C30 retains only this bit while its
        # first profile write replaces the remaining fields; no ready bit is set.
        self.configuration = {0x06000004: 0}
        # Virtual reset policy: no requested clocks. Original BB9034/BB9050
        # expose a set/clear bitmap, but no physical reset value or clock rate.
        # This records requests only; it neither completes work nor advances time.
        self.requested_clock_mask = 0
        # Virtual initial pin mode0, not recovered factory pin configuration.
        # Native init/shutdown retain their conditional full stores6/3.
        self.signal_pin_mode = 0
        self.transactions = deque(maxlen=64)
        self.interrupts = InterruptController()
        self.timers = Timers(trace=machine.trace)
        self.interrupts.register_source(ALARM_SOURCE, ALARM_OWNER)
        self.free_counter_alarm = FreeCounterAlarm(machine)
        self.interrupts.register_source(FRAME_SOURCE, FRAME_OWNER)
        self.frame_clock = Source1PeriodicClock(machine)
        self.frame_snapshot = Source1FrameSnapshot(machine)
        self.log_timestamp = LogFrameTimestamp(machine)
        self.error_log_timestamp = ErrorLogFrameTimestamp(machine)
        self.property_word = PropertyWordInput(machine)
        self.deadline_timer = DeadlineTimerCounter18(machine)
        self.queued_timer = QueuedTimerCounter(machine)
        self.interrupts.register_source(QUEUED_SOURCE, QUEUED_OWNER)
        self.source0_timer = Source0TimerIRQ(machine)
        self.frame_power = Source1PowerCommand(machine)
        self.serial = SerialFIFO(machine)
        self.dsp_mailbox = DspMailbox(machine)
        self.keypad = Keypad(machine)
        self.lcd = LCDController(machine)
        self.power = PowerControl(machine)
        self.pwm = PwmConfig(machine)
        self.external_port = ExternalPort(machine)
        if getattr(getattr(machine, 'profile', None), 'virtual_external_port', False):
            from .external_link import ExternalLink, SOURCE, OWNER
            self.interrupts.register_source(SOURCE, OWNER)
            self.external_link = ExternalLink(machine)
        self.channel_config = ChannelConfig(machine)
        self.interrupt_setup = InterruptSetup(machine)
        self.window_config = WindowConfig(machine)
        self.aux_serial_config = AuxSerialConfig(machine)
        self.card_channel_config = CardChannelConfig(machine)
        self.e2_init = E2Initialization(machine)
        self.startup_sample = StartupSample(machine)
        self.source1_sample = Source1Sample(machine)

    def _record(self, operation, address, width, value=None):
        record = dict(operation=operation, address=address, width=width,
                      value=value, **self.machine.context())
        self.transactions.append(record)
        self.machine.trace('mmio', 'transaction', **record)

    def validate_state(self):
        """Saved data cannot authorize new registers or break the next access."""
        link = getattr(self, 'external_link', None)
        if getattr(getattr(self.machine, 'profile', None), 'virtual_external_port', False):
            from .external_link import ExternalLink, SOURCE, OWNER
            if (type(link) is not ExternalLink or link.machine is not self.machine
                    or self.interrupts.owners.get(SOURCE) != OWNER):
                raise ValueError('Invalid OT756 available external-link ownership')
        elif link is not None or 10 in self.interrupts.owners:
            raise ValueError('Unavailable OT756 policy cannot own an external-link service')
        if (type(getattr(self, 'card_channel_config', None)) is not CardChannelConfig
                or self.card_channel_config.machine is not self.machine):
            raise ValueError('Invalid OT756 live card-channel configuration ownership')
        if (type(getattr(self, 'dsp_mailbox', None)) is not DspMailbox
                or self.dsp_mailbox.machine is not self.machine):
            raise ValueError('Invalid OT756 DSP mailbox ownership')
        if (type(getattr(self, 'requested_clock_mask', None)) is not int
                or not 0 <= self.requested_clock_mask <= 0xFFFF):
            raise ValueError('Invalid OT756 saved requested clock mask')
        if (type(getattr(self, 'signal_pin_mode', None)) is not int
                or self.signal_pin_mode not in (0, 3, 6)):
            raise ValueError('Invalid OT756 saved signal pin mode')
        allowed = {address for address in RESET_CONFIG
                   if not self.interrupts.handles(address)} | set(PLATFORM_CONFIG) | set(CLOCK_CONFIG_WRITE_SITES) | set(WRITE_ONLY_PIN_SITES) | e000_config.ADDRESSES | {pin810_config.ADDRESS} | a800_serial.REGISTERS | channel_parameters.REGISTERS
        if (type(self.configuration) is not dict
                or 0x06000004 not in self.configuration
                or any(type(address) is not int or address not in allowed
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       or address in e000_config.ADDRESSES and value != 0
                       or address == pin810_config.ADDRESS and value not in (0, 1)
                       or address == 0x06000800 and value != 0x14
                       or address == 0x06000000 and value & 0x8000
                       or address in WRITE_ONLY_PIN_SITES and value not in (3, 0x8003)
                       or address in a800_serial.REGISTERS and value > 0xFF
                       for address, value in self.configuration.items())):
            raise ValueError('Invalid OT756 saved board configuration')
        a800_serial.validate_configuration(self.machine)
        channel_parameters.validate_configuration(self.machine)
        if not isinstance(self.transactions, deque) or self.transactions.maxlen != 64:
            raise ValueError('Invalid OT756 saved transaction history')
        keys = {'operation', 'address', 'width', 'value', 'pc', 'cpsr', 'mode', 'state', 'lr', 'sp'}
        for record in self.transactions:
            if (type(record) is not dict or set(record) != keys
                    or record['operation'] not in ('read', 'write', 'nor_read', 'nor_write')
                    or type(record['address']) is not int or not 0 <= record['address'] <= 0xFFFFFFFF
                    or type(record['width']) is not int or record['width'] not in (1, 2, 4, 8)
                    or any(type(record[key]) is not int or not 0 <= record[key] <= 0xFFFFFFFF
                           for key in ('pc', 'cpsr', 'lr', 'sp'))
                    or type(record['mode']) is not int or record['mode'] != record['cpsr'] & 31
                    or record['state'] != ('Thumb' if record['cpsr'] & 32 else 'ARM')):
                raise ValueError('Invalid OT756 saved transaction record')
            value = record['value']
            if (record['operation'] in ('read', 'nor_read') and value is not None
                    or record['operation'] in ('write', 'nor_write') and
                    (type(value) is not int or not 0 <= value < 1 << (8 * record['width']))):
                raise ValueError('Invalid OT756 saved transaction value')

    def _signal_pin_guard(self, width, *, write=False, value=None):
        context = self.machine.context()
        pc = context['pc']
        sites = PIN_WRITE_SITES if write else PIN_READ_SITES
        firmware = getattr(self.machine, 'firmware', None)
        if (width != 2 or pc not in sites or context['state'] != 'Thumb'
                or context['mode'] != 0x13
                or write and (type(value) is not int or value != PIN_WRITE_SITES[pc])
                or firmware is None or firmware.sha256 != IMAGE_SHA256):
            raise Trap(f'OT756 unsupported signal pin configuration context width={width} '
                       f'value={value!r}; {context}')
        start, size = (0x03B4B854, 0xBC) if pc < 0x03B4B910 else (0x03B4B910, 0x22)
        for address, count in ((start, size), (0x03B4BAA0, 0x14)):
            offset = address-0x03000000
            if self.machine.read(address, count) != firmware.data[offset:offset+count]:
                raise Trap(f'OT756 signal pin original code/literal identity; {context}')

    def _write_only_pin(self, address, width, value):
        context = self.machine.context()
        pc = context['pc']
        firmware = getattr(self.machine, 'firmware', None)
        sites = WRITE_ONLY_PIN_SITES[address]
        if (width != 2 or type(value) is not int or pc not in sites
                or value != sites[pc]
                or context['state'] != 'Thumb' or context['mode'] != 0x13
                or firmware is None or firmware.sha256 != IMAGE_SHA256):
            raise Trap(f'OT756 unsupported write-only pin configuration {address:#010x} '
                       f'width={width} value={value!r}; {context}')
        if pc < 0x03000000:
            if getattr(self.machine, 'remapped', None) is not True:
                raise Trap(f'OT756 write-only pin copied-code lifetime; {context}')
            spans = ((COPIED_PIN_START, COPIED_PIN_RAW, COPIED_PIN_SIZE),)
        else:
            original_spans = next(spans for start, end, spans in WRITE_ONLY_PIN_GUARDS
                                  if start <= pc < end)
            spans = tuple((start, start-0x03000000, size) for start, size in original_spans)
        for start, offset, size in spans:
            if (len(firmware.data[offset:offset+size]) != size
                    or self.machine.read(start, size) != firmware.data[offset:offset+size]):
                raise Trap(f'OT756 write-only pin original code/literal identity; {context}')
        # This records only the native store. It does not select an LCD driver,
        # acknowledge a transfer or authorize register readback / adjacent pins.
        self.configuration[address] = value

    def read(self, address, width):
        self._record('read', address, width)
        if a800_serial.owns_site(self.machine,address):
            return a800_serial.read(self.machine,address,width)
        if card_pin_mode.owns_site(self.machine,address):
            return card_pin_mode.read(self.machine,address,width)
        if pin810_config.owns_site(self.machine,address):
            return pin810_config.read(self.machine,address,width)
        if self.property_word.handles(address):
            return self.property_word.read(address, width)
        if self.window_config.handles(address):
            return self.window_config.read(address, width)
        if mailbox_selector_gate.owns_site(self.machine, address):
            return mailbox_selector_gate.read(self.machine, address, width)
        if self.interrupt_setup.handles(address):
            return self.interrupt_setup.read(address, width)
        if channel_parameters.owns_site(self.machine,address):
            return channel_parameters.read(self.machine,address,width)
        if self.channel_config.owns_site(address):
            return self.channel_config.read(address,width)
        if external_port_completion.owns_site(self.machine,address):
            return external_port_completion.read(self.machine,address,width)
        link = getattr(self, 'external_link', None)
        if link is not None and link.handles(address) and not (
                address == 0x02000000 and self.external_port.stage != 'available'):
            return link.read(address, width)
        if self.external_port.handles(address):
            return self.external_port.read(address, width)
        if self.e2_init.handles(address):
            return self.e2_init.read(address,width)
        if self.source1_sample.owns_site(address):
            return self.source1_sample.read(address,width)
        if self.startup_sample.owns_site(address):
            return self.startup_sample.read(address,width)
        if self.lcd.handles(address):
            return self.lcd.read(address, width)
        if address == PIN_MODE:
            self._signal_pin_guard(width)
            return self.signal_pin_mode
        if self.keypad.handles(address):
            return self.keypad.read(address, width)
        if self.card_channel_config.owns_site(address):
            return self.card_channel_config.read(address, width)
        if self.aux_serial_config.owns_site(address):
            return self.aux_serial_config.read(address, width)
        if self.power.handles(address):
            self.aux_serial_config.cold_access()
            return self.power.read(address, width)
        if self.pwm.handles(address):
            return self.pwm.read(address, width)
        if self.serial.handles(address):
            return self.serial.read(address, width)
        if self.free_counter_alarm.handles(address):
            return self.free_counter_alarm.read(address, width)
        if self.frame_clock.handles(address):
            return self.frame_clock.read(address, width)
        from . import task_frame_fields
        if task_frame_fields.owns_site(self.machine, address):
            return task_frame_fields.read(self.machine, address, width)
        from . import task_header_fields
        if task_header_fields.owns_site(self.machine, address):
            return task_header_fields.read(self.machine, address, width)
        if DspMailbox.handles(address):
            mailbox = self.dsp_mailbox
            if type(mailbox) is not DspMailbox or mailbox.machine is not self.machine:
                raise Trap('OT756 DSP mailbox ownership changed')
            if mailbox.owns_site(address):
                return mailbox.read(address, width)
        if self.source0_timer.owns_site(address):
            return self.source0_timer.read(address, width)
        error_log = getattr(self, 'error_log_timestamp', None)
        if (type(error_log) is ErrorLogFrameTimestamp and error_log.machine is self.machine
                and error_log.handles(address) and error_log.owns_site()):
            return error_log.read(address, width)
        log = getattr(self, 'log_timestamp', None)
        if (type(log) is LogFrameTimestamp and log.machine is self.machine
                and log.handles(address) and log.owns_site()):
            return log.read(address, width)
        if self.frame_snapshot.handles(address):
            return self.frame_snapshot.read(address, width)
        if self.deadline_timer.owns_site(address):
            return self.deadline_timer.read(address,width)
        if self.deadline_timer.handles(address):
            return self.deadline_timer.read(address, width)
        if self.queued_timer.handles(address):
            return self.queued_timer.read(address, width)
        if self.interrupts.handles(address):
            return self.interrupts.read(address, width)
        if self.timers.handles(address):
            return self.timers.read(address, width)
        if address == 0x0600080C and width in (2, 4):
            # ARM B6AECC reads a word; Thumb B477DC reads a halfword.
            # Both observe the same virtual latch, with no read acknowledgement.
            # Virtual cold-start latch, not an electrical factory reset value.
            return self.machine.profile.startup_latch
        if address == 0x06000818 and width == 2:
            # Original 03B4873E tests bit zero separately from the startup latch.
            return self.machine.profile.reset_cause
        if address == 0x06000000 and self.machine.context()['pc'] in CLOCK_SELECTOR_SPANS:
            context = self.machine.context()
            pc = context['pc']
            start, size = CLOCK_SELECTOR_SPANS[pc]
            firmware = getattr(self.machine, 'firmware', None)
            if (width != 2 or context['state'] != 'Thumb' or context['mode'] != 0x13
                    or firmware is None or firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(start, size) != firmware.data[start-0x03000000:start-0x03000000+size]):
                raise Trap(f'OT756 unsupported original clock-selector read context; {context}')
            if pc == 0x03BBA1D6:
                link = getattr(self, 'external_link', None)
                if (not getattr(self.machine.profile, 'virtual_external_port', False)
                        or link is None or link.machine is not self.machine
                        or link.phase != 'started' or self.external_port.stage != 'available'
                        or context['lr'] != 0x03B24EB1 or self.machine.cpu.reg(0) != address
                        or self.machine.u32(0x3C330) != 0x03B24CE7):
                    raise Trap(f'OT756 external-link clock selector lacks native initialization; {context}')
            if address not in self.configuration:
                raise Trap(f'OT756 clock-selector configuration not initialized; {context}')
            # Native BBAE9C/BBA1D0 extract stored bits4..6, then interwork to original
            # ARM STRH bus timing configuration. No ready/status bit is added.
            return self.configuration[address]
        if address in CLOCK_CONFIG_READ_SITES:
            context = self.machine.context()
            pc = context['pc']
            if (width != 2 or pc not in CLOCK_CONFIG_READ_SITES[address]
                    or context['state'] != 'Thumb' or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported clock-configuration read context; {context}')
            # B38C30 preserves bit8 while replacing other fields from native
            # resource1A00; B2BD0E explicitly ORs bit8. Neither polls status.
            return self.configuration[address]
        if address == 0x0600403C:
            context = self.machine.context()
            pc = context['pc']
            value = self.machine.profile.virtual_revision_id
            if value is None:
                raise Trap(f'OT756 revision identity unresolved; virtual policy disabled; {context}')
            if (width != 2 or pc not in REVISION_SITES or context['state'] != 'Thumb'
                    or context['mode'] != 0x13 or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported revision-identity context; {context}')
            # Original full-word comparisons recognize these alternatives.
            # Selecting one is virtual policy; the physical factory ID is unknown.
            return value
        if address in CONFIG_READ_SITES and address in self.configuration and width == 2:
            context = self.machine.context()
            pc = context['pc']
            offset = pc - 0x03000000
            if (pc not in CONFIG_READ_SITES[address] or context['state'] != 'Thumb'
                    or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[offset:offset+2]):
                raise Trap(f'OT756 unimplemented configuration-read context; {context}')
            # Original ARM reset C00680 writes 8A6A. These Thumb consumers
            # inspect two-bit routing fields to choose pin-configuration banks;
            # they do not poll readiness or acknowledge a peripheral cause.
            return self.configuration[address]
        # Original 03BBA8C6 performs a halfword read/modify/write on this
        # initialized pin-configuration bank. This is storage, never ready bits.
        if (0x06008000 <= address <= 0x060080BC and address in self.configuration
                and address not in WRITE_ONLY_PIN_SITES and width == 2):
            return self.configuration[address]
        raise Trap(f'OT756 unimplemented MMIO read {address:#010x} width={width}; '
                   f'{self.machine.context()}')

    def write(self, address, width, value):
        self._record('write', address, width, value)
        if a800_serial.owns_site(self.machine,address):
            return a800_serial.write(self.machine,address,width,value)
        if card_pin_mode.owns_site(self.machine,address):
            return card_pin_mode.write(self.machine,address,width,value)
        if e000_config.owns_site(self.machine,address):
            return e000_config.write(self.machine,address,width,value)
        if pin810_config.owns_site(self.machine,address):
            return pin810_config.write(self.machine,address,width,value)
        if self.property_word.handles(address):
            return self.property_word.write(address, width, value)
        if self.window_config.handles(address):
            return self.window_config.write(address, width, value)
        if mailbox_selector_gate.owns_site(self.machine, address):
            return mailbox_selector_gate.write(self.machine, address, width, value)
        if self.interrupt_setup.handles(address):
            return self.interrupt_setup.write(address, width, value)
        if channel_parameters.owns_site(self.machine,address):
            return channel_parameters.write(self.machine,address,width,value)
        if self.channel_config.owns_site(address):
            return self.channel_config.write(address,width,value)
        if external_port_completion.owns_site(self.machine,address):
            return external_port_completion.write(self.machine,address,width,value)
        link = getattr(self, 'external_link', None)
        if link is not None and link.handles(address):
            return link.write(address, width, value)
        if self.external_port.handles(address):
            return self.external_port.write(address, width, value)
        if self.e2_init.handles(address):
            return self.e2_init.write(address,width,value)
        if self.source1_sample.owns_site(address):
            return self.source1_sample.write(address,width,value)
        if self.startup_sample.owns_site(address):
            return self.startup_sample.write(address,width,value)
        if self.lcd.handles(address):
            return self.lcd.write(address, width, value)
        if address == PIN_MODE:
            self._signal_pin_guard(width, write=True, value=value)
            self.signal_pin_mode = value
            return
        if address in WRITE_ONLY_PIN_SITES:
            return self._write_only_pin(address, width, value)
        if self.keypad.handles(address):
            return self.keypad.write(address, width, value)
        if self.card_channel_config.owns_site(address):
            return self.card_channel_config.write(address, width, value)
        if self.aux_serial_config.owns_site(address):
            return self.aux_serial_config.write(address, width, value)
        if self.power.handles(address):
            self.aux_serial_config.cold_access()
        if self.frame_power.owns_site(address):
            return self.frame_power.write(address, width, value)
        if self.power.handles(address) and not (address == 0x06000800 and value == 0x14):
            # Original startup command14 remains the separate guarded init;
            # the power endpoint owns only the cold shutdown command10/1 path.
            return self.power.write(address, width, value)
        if self.pwm.handles(address):
            return self.pwm.write(address, width, value)
        if self.serial.handles(address):
            return self.serial.write(address, width, value)
        if self.free_counter_alarm.handles(address):
            return self.free_counter_alarm.write(address, width, value)
        if self.frame_clock.handles(address):
            return self.frame_clock.write(address, width, value)
        if DspMailbox.handles(address):
            mailbox = self.dsp_mailbox
            if type(mailbox) is not DspMailbox or mailbox.machine is not self.machine:
                raise Trap('OT756 DSP mailbox ownership changed')
            if mailbox.owns_site(address):
                return mailbox.write(address, width, value)
        if self.source0_timer.owns_site(address):
            return self.source0_timer.write(address, width, value)
        error_log = getattr(self, 'error_log_timestamp', None)
        if (type(error_log) is ErrorLogFrameTimestamp and error_log.machine is self.machine
                and error_log.handles(address) and error_log.owns_site()):
            return error_log.write(address, width, value)
        log = getattr(self, 'log_timestamp', None)
        if (type(log) is LogFrameTimestamp and log.machine is self.machine
                and log.handles(address) and log.owns_site()):
            return log.write(address, width, value)
        if self.frame_snapshot.handles(address):
            return self.frame_snapshot.write(address, width, value)
        if self.deadline_timer.owns_site(address):
            return self.deadline_timer.write(address,width,value)
        if self.deadline_timer.handles(address):
            return self.deadline_timer.write(address, width, value)
        if self.queued_timer.handles(address):
            return self.queued_timer.write(address, width, value)
        if self.interrupts.handles(address):
            return self.interrupts.write(address, width, value)
        if self.timers.handles(address):
            return self.timers.write(address, width, value)
        if address in CLOCK_CONFIG_WRITE_SITES:
            context = self.machine.context()
            pc = context['pc']
            if (width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF
                    or address == 0x06000000 and value & 0x8000
                    or pc not in CLOCK_CONFIG_WRITE_SITES[address]
                    or context['state'] != 'Thumb' or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported clock-configuration write context; {context}')
            self.configuration[address] = value
            return
        if address in CLOCK_COMMANDS:
            context = self.machine.context()
            pc = CLOCK_COMMANDS[address]
            offset = pc - 0x03000000
            if (width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF
                    or context['pc'] != pc or context['state'] != 'Thumb'
                    or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[offset:offset+2]):
                raise Trap(f'OT756 unimplemented clock-control context; {context}')
            if address == 0x06000010:
                self.requested_clock_mask |= value
            else:
                self.requested_clock_mask &= ~value
            return
        if address in PLATFORM_CONFIG and width == 2:
            context = self.machine.context()
            if (context['pc'] != PLATFORM_CONFIG[address] or context['state'] != 'Thumb'
                    or context['mode'] != 0x13 or address == 0x06000800 and value != 0x14):
                raise Trap(f'OT756 unimplemented platform-control write {address:#010x} '
                           f'width={width} value={value:#x}; {context}')
            self.configuration[address] = value
            return
        if address in RESET_CONFIG and width == 2:
            link = getattr(self, 'external_link', None)
            if link is not None:
                link.observe_pin_write(address, width, value)
            self.configuration[address] = value
            return
        raise Trap(f'OT756 unimplemented MMIO write {address:#010x} width={width} '
                   f'value={value:#x}; {self.machine.context()}')
