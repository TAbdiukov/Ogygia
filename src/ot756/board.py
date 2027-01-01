"""Width-aware board services available independently of firmware callers.

Write acceptance here records configuration only. It does not manufacture
status, timer progress, IRQ completion or successful peripheral operations.
"""
from collections import deque
from hashlib import sha256
from weakref import WeakKeyDictionary
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .external_port import ExternalPort
from . import external_port_completion, ui_leaf_type
from . import a800_serial
from .uart import UartChannels, REGISTERS as UART_REGISTERS
from .channel_config import ChannelConfig
from . import channel_parameters
from .interrupt_setup import InterruptSetup
from .window_config import WindowConfig
from .aux_serial_config import AuxSerialConfig
from .card_channel_config import CardChannelConfig, aux_owns
from .card_channel_transport import CardChannelTransport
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
from .source0_sample import Source0Sample
from .interrupts import InterruptController
from .keypad import Keypad
from .lcd import LCDController, DATA_BASE as LCD_DATA_BASE, DATA_SIZE as LCD_DATA_SIZE
from .power import PowerControl
from .platform_services import E2Initialization, StartupSample
from .pwm import PwmConfig
from .sound import SoundChip
from .serial_fifo import SerialFIFO
from .timers import Timers
from . import e000_config, pin810_config, card_pin_mode

# Binary reset 03C005AC..03C007C4 writes these halfword registers. Their
# downstream physical effects remain unknown. Known storage/readback below
# is virtual policy, separate from command and status owners.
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
# Original B426DC/B426FA/B427E4 and B4241C/B42746/B4280A write these
# controls. No read or physical sleep/wake effect has been established.
# Record only the native requests; IRQ delivery and CPU/device time stay live.
WRITE_ONLY_REQUEST_VALUES = {0x060028DC: frozenset((0, 3)),
                             0x06003000: frozenset((0, 1))}
POLICY = 'ot756-general-services-board-storage-v10'
# Known configuration endpoints have virtual zero reset storage and full
# halfword readback. Command/status devices above retain their own protocols.
# The former caller tables remain as binary-evidence/fixture navigation only.
STORED_CONFIG = (RESET_CONFIG | frozenset(PLATFORM_CONFIG) |
                 frozenset(CLOCK_CONFIG_WRITE_SITES))
WRITE_ONLY_CONFIG = frozenset((0x06000800, *WRITE_ONLY_PIN_SITES))
# Original B4A13A samples selector bits3..5 and B4A17A samples bit15. These
# optional external levels describe a virtual boot cable, not driver state.
BOOT_ACCESSORY_SELECTORS = {'diagnostic-uart0': 2 << 3, 'diagnostic-uart1': 3 << 3}
# Host-only cryptographic authorization, never an archived field or live-state
# result. Foreign test-image owners retain their original per-access callback.
_STORAGE_IMAGE_PINS = WeakKeyDictionary()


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
        self.timers = Timers(trace=machine.trace, machine=machine)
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
        self.uart = UartChannels(machine)
        self.dsp_mailbox = DspMailbox(machine)
        self.keypad = Keypad(machine)
        self.lcd = LCDController(machine)
        self.power = PowerControl(machine)
        self.pwm = PwmConfig(machine)
        self.sound = SoundChip(machine)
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
        self.card_channel_transport = CardChannelTransport(machine,self.card_channel_config)
        self.e2_init = E2Initialization(machine)
        self.startup_sample = StartupSample(machine)
        self.source1_sample = Source1Sample(machine)
        self.source0_sample = Source0Sample(machine)

    def _record(self, operation, address, width, value=None):
        record = dict(operation=operation, address=address, width=width,
                      value=value, **self.machine.context())
        self.transactions.append(record)
        self.machine.trace('mmio', 'transaction', **record)

    def validate_state(self):
        """Saved data cannot authorize new registers or break the next access."""
        if type(self.source0_sample) is not Source0Sample or self.source0_sample.machine is not self.machine:
            raise ValueError('Invalid OT756 Source0 cleanup sample ownership')
        if type(self.sound) is not SoundChip or self.sound.machine is not self.machine:
            raise ValueError('Invalid OT756 sound ownership')
        self.sound.validate_state()
        link = getattr(self, 'external_link', None)
        self.sound.validate_transfer(link.transfer if link is not None else None)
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
        if (type(getattr(self, 'card_channel_transport', None)) is not CardChannelTransport
                or self.card_channel_transport.machine is not self.machine
                or self.card_channel_transport.bank is not self.card_channel_config):
            raise ValueError('Invalid OT756 card transport ownership')
        # Full transport proof follows legacy bank completion in state.after_load.
        if (type(getattr(self, 'dsp_mailbox', None)) is not DspMailbox
                or self.dsp_mailbox.machine is not self.machine):
            raise ValueError('Invalid OT756 DSP mailbox ownership')
        if (type(getattr(self, 'requested_clock_mask', None)) is not int
                or not 0 <= self.requested_clock_mask <= 0xFFFF):
            raise ValueError('Invalid OT756 saved requested clock mask')
        if (type(getattr(self, 'signal_pin_mode', None)) is not int
                or not 0 <= self.signal_pin_mode <= 0xFFFF):
            raise ValueError('Invalid OT756 saved signal pin mode')
        allowed = {address for address in RESET_CONFIG
                   if not self.interrupts.handles(address)} | set(PLATFORM_CONFIG) | set(CLOCK_CONFIG_WRITE_SITES) | set(WRITE_ONLY_PIN_SITES) | e000_config.ADDRESSES | {pin810_config.ADDRESS,card_pin_mode.ADDRESS} | UART_REGISTERS | channel_parameters.REGISTERS
        allowed |= WRITE_ONLY_REQUEST_VALUES.keys()
        if (type(self.configuration) is not dict
                or 0x06000004 not in self.configuration
                or any(type(address) is not int or address not in allowed
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       or address == 0x06000800 and value != 0x14
                       or address in UART_REGISTERS and value > 0xFF
                       or address in WRITE_ONLY_REQUEST_VALUES and value not in WRITE_ONLY_REQUEST_VALUES[address]
                       for address, value in self.configuration.items())):
            raise ValueError('Invalid OT756 saved board configuration')
        if type(getattr(self, 'uart', None)) is not UartChannels or self.uart.machine is not self.machine:
            raise ValueError('Invalid OT756 live UART ownership')
        self.uart.validate_state()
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

    def _storage_image(self, firmware):
        pin = _STORAGE_IMAGE_PINS.get(self)
        if pin is not None:
            return (firmware is pin[0] and type(firmware) is FirmwareImage
                    and firmware.data is pin[1] and firmware.file_data is pin[2]
                    and type(firmware.data) is bytes and firmware.data is firmware.file_data)
        if type(firmware) is FirmwareImage:
            data, raw = firmware.data, firmware.file_data
            if (type(data) is not bytes or type(raw) is not bytes or data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256):
                return False
            _STORAGE_IMAGE_PINS[self] = (firmware, data, raw)
            return True
        # Preserve callback/exception behavior for unpinned foreign test owners;
        # they cannot inherit or replace canonical immutable authorization.
        return firmware.sha256 == IMAGE_SHA256

    def _storage_guard(self, address, width, *, write=False, value=None):
        """Reject unsafe bus use, without interpreting the caller's ABI."""
        context = self.machine.context()
        firmware = getattr(self.machine, 'firmware', None)
        if (type(address) is not int or type(width) is not int or width != 2
                or write and (type(value) is not int or not 0 <= value <= 0xFFFF)
                or firmware is None or not self._storage_image(firmware)):
            raise Trap(f'OT756 configuration storage {address:#010x} width={width} '
                       f'value={value!r}; {context}')
        lease = getattr(self.machine, 'device_transaction', None)
        if (getattr(self.machine, 'pending', None) is not None or
                lease is not None and (not write or type(lease) is not tuple
                    or len(lease) != 3 or lease[0] is not self
                    or type(lease[1]) is not int or type(lease[2]) is not int
                    or lease[1:] != (address, address+width))):
            raise Trap(f'OT756 configuration storage conflicting transaction; {context}')
        if type(self.configuration) is not dict:
            raise Trap(f'OT756 configuration storage invalid backing; {context}')

    def _stored_read(self, address, width):
        self._storage_guard(address, width)
        value = self.configuration.get(address, 0)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap(f'OT756 configuration storage invalid halfword {address:#010x}')
        return value

    def _boot_accessory(self):
        value = getattr(self.machine.profile, 'virtual_boot_accessory', None)
        if value is not None and (type(value) is not str or value not in BOOT_ACCESSORY_SELECTORS):
            raise Trap('OT756 invalid virtual boot accessory input')
        return value

    def _write_only_pin(self, address, width, value):
        self._storage_guard(address, width, write=True, value=value)
        # This records only the native store. It does not select an LCD driver,
        # acknowledge a transfer or authorize register readback / adjacent pins.
        self.configuration[address] = value

    def read(self, address, width):
        self._record('read', address, width)
        if address in (0x060080D4, 0x060080B4):
            accessory = self._boot_accessory()
            if accessory is not None:
                if address == 0x060080D4:
                    self._storage_guard(address, width)
                    return BOOT_ACCESSORY_SELECTORS[accessory]
                return self._stored_read(address, width) | 0x8000
        if ui_leaf_type.handles(address):
            return ui_leaf_type.read(self.machine, address, width)
        if address in (0x060028A8, 0x060028AC) and type(self.interrupts) is InterruptController:
            return self.interrupts.read(address, width)
        if aux_owns(self.machine,address):
            return self.aux_serial_config.read(address,width)
        if self.card_channel_transport.handles(address):
            return self.card_channel_transport.read(address,width)
        if self.uart.handles(address):
            return self.uart.read(address,width)
        if card_pin_mode.owns_site(self.machine,address):
            return card_pin_mode.read(self.machine,address,width)
        if pin810_config.owns_site(self.machine,address):
            return pin810_config.read(self.machine,address,width)
        if e000_config.owns_site(self.machine,address):
            return e000_config.read(self.machine,address,width)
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
        if self.source0_sample.owns_site(address):
            return self.source0_sample.read(address,width)
        if self.startup_sample.owns_site(address):
            return self.startup_sample.read(address,width)
        if self.lcd.handles(address):
            return self.lcd.read(address, width)
        if address == PIN_MODE:
            self._storage_guard(address, width)
            if type(self.signal_pin_mode) is not int or not 0 <= self.signal_pin_mode <= 0xFFFF:
                raise Trap('OT756 configuration storage invalid signal pin halfword')
            return self.signal_pin_mode
        if self.keypad.handles(address):
            return self.keypad.read(address, width)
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
            return self.machine.profile.startup_latch | (0x1000 if self._boot_accessory() is not None else 0)
        if address == 0x06000818 and width == 2:
            # Original 03B4873E tests bit zero separately from the startup latch.
            return self.machine.profile.reset_cause
        if address == 0x0600403C:
            context = self.machine.context()
            value = self.machine.profile.virtual_revision_id
            if value is None:
                raise Trap(f'OT756 revision identity unresolved; virtual policy disabled; {context}')
            self._storage_guard(address, width)
            # Original full-word comparisons recognize these alternatives.
            # Selecting one is virtual policy; the physical factory ID is unknown.
            return value
        if address in STORED_CONFIG and address not in WRITE_ONLY_CONFIG:
            return self._stored_read(address, width)
        raise Trap(f'OT756 unimplemented MMIO read {address:#010x} width={width}; '
                   f'{self.machine.context()}')

    def write(self, address, width, value):
        self._record('write', address, width, value)
        # The panel data aperture is disjoint from board-control registers.
        # Avoid testing the unrelated peripheral owners for every pixel store.
        if (LCD_DATA_BASE <= address < LCD_DATA_BASE+LCD_DATA_SIZE and type(self.lcd) is LCDController
                and self.lcd.handles is LCDController.handles):
            return self.lcd.write(address, width, value)
        if aux_owns(self.machine,address):
            return self.aux_serial_config.write(address,width,value)
        if self.card_channel_transport.handles(address):
            return self.card_channel_transport.write(address,width,value)
        if self.uart.handles(address):
            return self.uart.write(address,width,value)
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
        if self.source0_sample.owns_site(address):
            return self.source0_sample.write(address,width,value)
        if self.startup_sample.owns_site(address):
            return self.startup_sample.write(address,width,value)
        if self.lcd.handles(address):
            return self.lcd.write(address, width, value)
        if address == PIN_MODE:
            self._storage_guard(address, width, write=True, value=value)
            self.signal_pin_mode = value
            return
        if address in WRITE_ONLY_PIN_SITES:
            return self._write_only_pin(address, width, value)
        if self.keypad.handles(address):
            return self.keypad.write(address, width, value)
        if self.power.handles(address):
            self.aux_serial_config.cold_access()
        if self.frame_power.owns_site(address):
            return self.frame_power.write(address, width, value)
        from . import power_command_pulse
        if power_command_pulse.owns_site(self.machine,address,value):
            return power_command_pulse.write(self.machine,address,width,value)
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
        if address in CLOCK_COMMANDS:
            self._storage_guard(address, width, write=True, value=value)
            if address == 0x06000010:
                self.requested_clock_mask |= value
            else:
                self.requested_clock_mask &= ~value
            return
        if address in WRITE_ONLY_REQUEST_VALUES:
            self._storage_guard(address, width, write=True, value=value)
            if value not in WRITE_ONLY_REQUEST_VALUES[address]:
                raise Trap('OT756 write-only request has an unsupported native halfword value')
            self.configuration[address] = value
            return
        if address in STORED_CONFIG:
            self._storage_guard(address, width, write=True, value=value)
            if address == 0x06000800 and value != 0x14:
                raise Trap('OT756 configuration storage cannot replace power commands')
            link = getattr(self, 'external_link', None)
            if link is not None and address in RESET_CONFIG:
                link.observe_pin_write(address, width, value)
            self.configuration[address] = value
            return
        raise Trap(f'OT756 unimplemented MMIO write {address:#010x} width={width} '
                   f'value={value:#x}; {self.machine.context()}')
