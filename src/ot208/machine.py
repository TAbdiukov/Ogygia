"""Original OT-208 instructions on a strict, bounded machine model."""
from collections import deque
import hashlib

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from unicorn import (UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC, UC_HOOK_CODE,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE)
from .profile import OT208Profile, FIRMWARE_SHA256
from .flash import NorFlash, NATIVE_ERASE_SECTORS
from .flash_bus import FlashBus
from .bootstrap import assert_bootstrap
from .interrupts import InterruptController
from .download import DownloadPorts
from .gpio import GPIO
from .lcd import LCDController
from .timers import GPTTimers
from .external_interrupts import ExternalInterrupts
from .keypad import Keypad
from .uart import UARTController
from .rtc import RTCRegisters
from .display import LCDFrameCapture
from .provisioning import create_security_engine
from .security_operation import WRAPPERS, capture_native_security_call
from .nvram_context import capture_native_nvram_context
from .startup_config import StartupConfiguration
from .task_evidence import NativeTaskEvidence
from .tdma_clock import TDMAClock
from .bsi import BSIRegisters
from .dsp_patch import DSPPatchConfiguration
from .afe_config import AFEConfiguration
from .power_gates import PowerGates
from .queue_evidence import NativeQueueEvidence
from .apc import APCRegisters
from .dsp_boot_peer import VirtualDSPBootPeer
from .afc import AFCRegisters
from .bfe_config import BFEConfiguration
from .analog_revision import AnalogRevisionInput
from .bpi import BPIRegisters
from .opaque_dsp_word import OpaqueDSPBootWord
from .variant import (UNLOCKED_VARIANT, UNLOCKED_TIMING_LATCHES,
                      load_unlocked, assert_unlocked_bootstrap, unlocked_virtual_identity)


class OT208Board:
    # Exact observed register access forms, with an explicit virtual reset 0.
    SHADOWS = {0x801700C0: ((2, 4), (4,)), 0x80000304: ((2,), (2,))}
    INIT_WRITES = {0x8020022C: (2, (0x3D,)), 0x50000000: (2, (0,)),
        0x80300000: (2, (0xC, 0xD, 0xE, 0xF)),
        0x80320000: (2, (0xC, 0xD, 0xE, 0xF)),
        **{address: (4, None) for address in range(0x80310000, 0x80310104, 4)}}
    ADVANCED_SHADOWS = {address: ((2,), (2,)) for address in
        (0x8016000C, 0x80150000, 0x80150004, 0x80150008, 0x8015000C, 0x80150010, 0x80150014,
         0x80040000, 0x80040004, 0x8004000C,
         *range(0x80500800, 0x80500820, 4))}
    ADVANCED_WRITES = {0x80000324: (1, 8, 0x80, 0x100, 0x400), 0x80000314: (0x80,), 0x80000318: (1,), 0x80200400: (6000,),
        0x80200404: (0,), 0x8020016C: (3,), 0x8027000C: (2968,),
        0x8021004C: (31,), 0x80500700: (0,)}
    def __init__(self, machine):
        self.machine = machine
        self.accesses = deque(maxlen=64)
        self.remap_state = 0
        self.config = {}
        self.dsp_peer = None
        self.analog_revision = (AnalogRevisionInput(machine.firmware.data, memory_read=machine.read,
                                                   value=machine.profile.analog_revision)
                                if machine.profile.analog_revision is not None else None)
        self.power_gates = (PowerGates(self.config)
                            if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.clock_setup else None)
        self.startup = (StartupConfiguration(self.config)
                        if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.patch = (DSPPatchConfiguration(self.config)
                      if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.afe = (AFEConfiguration(self.config)
                    if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.bfe = (BFEConfiguration(self.config, machine=machine,
                                    opaque_calrcout=machine.profile.mode == 'ui-first')
                    if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.seed_state = 'idle'
        self.conversions = 0
        self.last_poll = None
        self.poll_count = 0

    def access(self, address, width, direction, value=None):
        event = dict(address=address, width=width, direction=direction,
                     value=value, pc=self.machine.cpu.reg(15), task='bootstrap')
        self.accesses.append(event)
        self.machine.trace('mmio', 'access', **event)
        return event

    def read(self, address, width):
        try:
            value = self.read_value(address, width)
        except Trap:
            self.access(address, width, 'read')
            raise
        self.access(address, width, 'read', value)
        key = (address, width, self.machine.cpu.reg(15), value)
        self.poll_count = self.poll_count + 1 if key == self.last_poll else 1
        self.last_poll = key
        if self.poll_count > self.machine.profile.poll_limit:
            raise Trap(f'Poll stalled: address={address:#010x}, width={width}, '
                       f'pc={key[2]:#010x}, value={value:#x}, count={self.poll_count}')
        return value

    def read_value(self, address, width):
        p = self.machine.profile
        opaque = getattr(self.machine, 'opaque_dsp_word', None)
        if opaque is not None:
            value = opaque.read_override(address, width, pc=self.machine.cpu.reg(15),
                                         sp=self.machine.cpu.reg(13), r4=self.machine.cpu.reg(4))
            if value is not None:
                self.machine.arm_opaque_sequence()
                return value
        if self.analog_revision is not None:
            value = self.analog_revision.read_override(address, width, pc=self.machine.cpu.reg(15))
            if value is not None:
                return value
        if self.dsp_peer is not None:
            value = self.dsp_peer.read_override(address, width, pc=self.machine.cpu.reg(15))
            if value is not None:
                return value
        for peripheral in (self.power_gates, self.patch, self.afe, self.bfe):
            if peripheral is not None:
                value = peripheral.read_override(address, width)
                if value is not None:
                    return value
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80220000 <= address < 0x80221000:
            return self.machine.bsi.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80250000 <= address < 0x80251000:
            return self.machine.apc.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80240000 <= address < 0x80241000:
            return self.machine.afc.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80230000 <= address < 0x80231000:
            return self.machine.bpi.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.timers and address in (
                0x80200000, 0x80200004, 0x80200008, 0x8020000C,
                0x80200010, 0x80200014, 0x80200018,
                0x80200180, 0x80200188, 0x8020018C, 0x80200190):
            return self.machine.tdma_clock.read(address, width)
        if self.startup is not None:
            value = self.startup.read_override(address, width)
            if value is not None:
                return value
        if (p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x80000100
                and width == 2 and address in self.config):
            return self.config[address]  # PLLCON native configuration, never a lock/ready response.
        if p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x80000114 and width == 2:
            return self.config.get(address, 0)  # SLEEP_CON reset; native IRQ clears MCU/AHB requests.
        if p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x8000011C and width == 2:
            return self.config.get(address, 0x33)  # Documented DSP selector fields reset to3 each.
        if (p.variant == UNLOCKED_VARIANT and p.advanced_startup and width == 2
                and address in UNLOCKED_TIMING_LATCHES):
            return self.config.get(address, 0)
        if p.security_engine and address in (0x801700C0, 0x801700C4, 0x801700C8, 0x801700CC, 0x801700D0):
            return self.machine.security.read(address, width)
        if p.timestamp and address == 0x80200230 and width == 4:
            return (self.machine.instruction_clock() // p.timestamp_divisor) & 0xFFFFFF
        if (p.rtc_calendar and 0x80210000 <= address < 0x80210100 and
                (p.boot_inputs or address not in (0x80210000, 0x80210050, 0x80210054, 0x8021005C))):
            return self.machine.rtc.read(address, width)
        if p.i2c_setup and address in (0x80070010, 0x80070048) and width == 2:
            return self.config.get(address, 0)
        if p.uarts and (0x80130000 <= address < 0x80131000 or 0x80180000 <= address < 0x80181000):
            return self.machine.uarts.read(address, width)
        if p.keypad and 0x80110000 <= address < 0x80111000:
            self.machine.ensure_boot_power()
            return self.machine.keypad.read(address, width)
        if p.boot_inputs:
            if address == 0x8021005C and width == 2:
                return self.config.get(address, p.power_cause)
            if address in (0x80210000, 0x80210050, 0x80210054) and width == 2:
                return self.config.get(address, 0)  # Explicit cold RTC signature policy.
            if 0x80020100 <= address < 0x80020200:
                return self.machine.external_interrupts.read(address, width)
        if p.timers and 0x80100000 <= address < 0x80101000:
            return self.machine.timers.read(address, width)
        if (p.advanced_startup and address in self.ADVANCED_SHADOWS
                and width in self.ADVANCED_SHADOWS[address][0]):
            return self.config.get(address, 0) & ((1 << (8 * width)) - 1)
        if p.lcd and (0x90000000 <= address < 0x90001000 or address in (0x90009000, 0x90009100)):
            return self.machine.lcd.read(address, width)
        if p.gpio and 0x80120000 <= address < 0x80121000:
            return self.machine.gpio.read(address, width)
        if p.downloads and self.machine.downloads.handles(address):
            return self.machine.downloads.read(address, width)
        if p.interrupts and 0x80020000 <= address < 0x80021000:
            return self.machine.interrupts.read(address, width)
        if p.seed_completion and width == 2:
            if address == 0x80200218:
                return self.config.get(address, 0)
            if address == 0x8020021C:
                return 2 if self.seed_state == 'ready' else 0
            if address in (0x80200224, 0x80200228) and self.seed_state == 'ready':
                return p.seed_low if address == 0x80200228 else p.seed_high
        if p.boot_registers and width == 2:
            identity = {0x80000000: p.software_revision, 0x80000008: p.hardware_code,
                        0x8000F010: p.boot_flags, 0x8000F018: p.feature_flags,
                        0x80040018: self.config.get(address, p.reset_reason),
                        0x80000010: 0}
            if address in identity:
                return identity[address]
        if p.boot_registers and address in self.SHADOWS and width in self.SHADOWS[address][0]:
            return self.config.get(address, 0) & ((1 << (8 * width)) - 1)
        if self.machine.profile.remap and address == 0x80010040 and width == 4:
            return self.remap_state
        if (p.memory_controller and self.remap_state == 3 and address == 0x80010050
                and width == 4 and address in self.config):
            return self.config[address]  # Native copied flash-helper read/modify/write.
        raise Trap(f'Unknown essential MMIO read: {address:#010x}, width={width}, '
                   f'pc={self.machine.cpu.reg(15):#010x}')

    def write(self, address, width, value):
        self.access(address, width, 'write', value)
        self.last_poll, self.poll_count = None, 0
        if (self.analog_revision is not None and self.analog_revision.write_override(address, width, value,
                pc=self.machine.cpu.reg(15))):
            return
        if (self.dsp_peer is not None and self.dsp_peer.write_override(address, width, value,
                pc=self.machine.cpu.reg(15), sp=self.machine.cpu.reg(13))):
            return
        if self.power_gates is not None and self.power_gates.write_override(
                address, width, value, pc=self.machine.cpu.reg(15)):
            if address >= 0x80000310:
                self.config[address] = value  # Retain command history separately from canonical state.
            if self.machine.profile.seed_completion and address == 0x80000328 and value == 1:
                self.seed_state = 'enabled'
            return
        for peripheral in (self.patch, self.afe, self.bfe):
            if peripheral is not None and peripheral.write_override(address, width, value):
                return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80220000 <= address < 0x80221000):
            self.machine.bsi.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80250000 <= address < 0x80251000):
            self.machine.apc.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80240000 <= address < 0x80241000):
            self.machine.afc.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80230000 <= address < 0x80231000):
            self.machine.bpi.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.timers
                and address in (0x80200000, 0x80200004, 0x80200008, 0x8020000C,
                                0x80200010, 0x80200014, 0x80200018,
                                0x80200180, 0x80200188, 0x8020018C, 0x80200190)):
            self.machine.tdma_clock.write(address, width, value)
            return
        if (self.startup is not None and not (address == 0x80000700 and width == 2)
                and self.startup.write_override(address, width, value)):
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.clock_setup
                and address == 0x80000114 and width == 2 and value == 0):
            self.config[address] = 0
            return  # An actual sleep request remains diagnostic until modeled.
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.clock_setup
                and address == 0x8000011C and width == 2 and not value & ~0x77):
            self.config[address] = value
            return
        if (self.machine.profile.advanced_startup and address == 0x80000314
                and width == 2 and value == 0):
            return  # PDN_SET1 is W1S; native UART channel2 writes no selected bit.
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.advanced_startup
                and width == 2 and address in UNLOCKED_TIMING_LATCHES):
            if value != 0:
                raise Trap(f'Unlocked TDMA event enable is unsupported: {address:#010x}, value={value:#x}')
            self.config[address] = value
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.advanced_startup
                and width == 2 and (address, value) in ((0x80000318, 0x76C), (0x80000328, 0x11),
                                                       (0x80000318, 0x440), (0x80000328, 0x33D))):
            # Native 0x080EBE88 uses the supplied mode1 and mode0 table pairs.
            # These are power-down SET2/CLEAR2 commands, not completion status.
            self.config[address] = value
            return
        if self.machine.profile.security_engine and address in (0x801700C0, 0x801700C4, 0x801700C8, 0x801700CC, 0x801700D0):
            self.machine.security.write(address, width, value)
            return
        if (self.machine.profile.rtc_calendar and 0x80210000 <= address < 0x80210100 and
                (self.machine.profile.boot_inputs or address not in (0x80210000, 0x80210050, 0x80210054, 0x8021005C))):
            self.machine.rtc.write(address, width, value)
            return
        if self.machine.profile.i2c_setup and address in (0x80070010, 0x80070048) and width == 2:
            self.config[address] = value
            return
        if self.machine.profile.uarts and (0x80130000 <= address < 0x80131000 or 0x80180000 <= address < 0x80181000):
            self.machine.uarts.write(address, width, value)
            return
        if self.machine.profile.keypad and 0x80110000 <= address < 0x80111000:
            self.machine.keypad.write(address, width, value)
            return
        if self.machine.profile.boot_inputs and width == 2 and address in (0x80210050, 0x80210054, 0x8021005C):
            self.config[address] = value
            return
        if self.machine.profile.boot_inputs and 0x80020100 <= address < 0x80020200:
            self.machine.external_interrupts.write(address, width, value)
            return
        if self.machine.profile.timers and 0x80100000 <= address < 0x80101000:
            self.machine.timers.write(address, width, value)
            return
        if self.machine.profile.advanced_startup and width == 2:
            if ((address in self.ADVANCED_SHADOWS and (address != 0x80500818 or
                    self.machine.profile.board_init or address in self.config))
                    or value in self.ADVANCED_WRITES.get(address, ())):
                self.config[address] = value
                return
            if address == 0x80040018 and value == 0xFFA:
                self.config[address] = value
                return
        if self.machine.profile.lcd and (0x90000000 <= address < 0x90001000 or address in (0x90009000, 0x90009100)):
            self.machine.lcd.write(address, width, value)
            return
        if self.machine.profile.gpio and 0x80120000 <= address < 0x80121000:
            self.machine.gpio.write(address, width, value)
            return
        if self.machine.profile.downloads and self.machine.downloads.handles(address):
            self.machine.downloads.write(address, width, value)
            return
        if self.machine.profile.startup_config:
            policy = self.INIT_WRITES.get(address)
            if policy and width == policy[0] and (policy[1] is None or value in policy[1]):
                self.config[address] = value
                return
            if address == 0x80000328 and width == 2 and value == 0x800 and self.seed_state == 'ready':
                self.config[address] = value
                return  # A later native gate operation, not a new conversion.
        if self.machine.profile.interrupts and 0x80020000 <= address < 0x80021000:
            self.machine.interrupts.write(address, width, value)
            return
        if self.machine.profile.board_init and address == 0x80500818 and width == 2 and value == 0x51:
            self.config[address] = value
            return
        if self.machine.profile.seed_completion and width == 2:
            if address == 0x80000328 and value == 1:
                self.seed_state = 'enabled'
                self.config[address] = value
                return
            if address == 0x80200220 and value == 0 and self.seed_state == 'enabled':
                self.seed_state = 'configured'
                self.config[address] = value
                return
            if address == 0x80200218 and value & 1 and self.seed_state in ('configured', 'ready'):
                self.seed_state = 'ready'
                self.conversions += 1
                self.config[address] = value
                self.machine.trace('timer', 'synthetic_seed_completion',
                    policy='deterministic result on native trigger; physical peripheral UNKNOWN',
                    low=self.machine.profile.seed_low, high=self.machine.profile.seed_high)
                return
        if (self.machine.profile.clock_setup and width == 2 and
                address in (0x80000320, 0x80000100, 0x80000110, 0x80000118, 0x80000700)):
            self.config[address] = ((self.config.get(address, 0) & 0xFFFF0000) | value
                                    if address == 0x80000700 else value)
            return
        if (self.machine.profile.memory_controller and self.remap_state == 3 and width == 4
                and address in (0x80010000, 0x80010008, 0x80010044, 0x80010050, 0x80010078)):
            self.config[address] = value
            return
        if self.machine.profile.boot_registers and address == 0x80040008 and width in (2, 4) and value == 0x1971:
            self.config[address] = value
            return
        if (self.machine.profile.boot_registers and address in self.SHADOWS
                and width in self.SHADOWS[address][1]):
            self.config[address] = value
            return
        if self.machine.profile.remap:
            if address in (0x80010000, 0x80010008) and width == 4 and value == 0x44004404:
                self.config[address] = value
                return
            if address == 0x80010040 and width == 2:
                if value == 2 and self.remap_state == 0 and all(
                        self.config.get(a) == 0x44004404 for a in (0x80010000, 0x80010008)):
                    self.machine.queue_remap('begin')
                    self.remap_state = 2
                    return
                if value == 3 and self.remap_state == 2:
                    self.machine.queue_remap('finish')
                    self.remap_state = 3
                    return
        raise Trap(f'Unknown essential MMIO write: {address:#010x}, width={width}, '
                   f'value={value:#x}, pc={self.machine.cpu.reg(15):#010x}')


class OT208Machine(CoreMachine):
    def __init__(self, firmware, profile=None, *, trace=None, stop_at=None):
        self.profile = profile or OT208Profile()
        self.opaque_dsp_word = None
        p = self.profile
        registers = (None,) * 15 + (p.entry,)
        super().__init__(CPUModel(p.backend),
                         reset_state=ResetState(p.reset_cpsr, registers),
                         trace=trace, native_hooks='auto', arm7_unaligned=False,
                         grouped_pending_hooks=True, sparse_code_hooks=True, stop_at=stop_at)
        self._instruction_entries = 0
        self.instruction_meter = self.cpu.native_hooks.sparse_code
        if self.instruction_meter is not None:
            self.instruction_meter.reset_meter(enabled=True)
        else:
            def count(uc, address, width, user):
                self._instruction_entries += 1
            self.uc.hook_add(UC_HOOK_CODE, count)
        self.remap_pending = None
        self.remap_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.apply_remap)
        self.frame_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.frame_boundary)
        self.variant_metadata = None
        if p.variant == UNLOCKED_VARIANT:
            variant_image, self.variant_metadata = load_unlocked(firmware, base=p.image_base)
            self.load_image(firmware, base=p.image_base, format='raw',
                            loader=lambda path, **options: variant_image)
        else:
            self.load_image(firmware, base=p.image_base, format='raw')
        self.firmware_sha256 = hashlib.sha256(self.firmware.data).hexdigest()
        self.map_image(permissions='rwx' if p.nor_identification else 'rx')
        # Reset-visible bytes are a mapping hypothesis, not preinstalled vectors.
        self.map_region(0, p.boot_window_size, 'reset-visible image window', perms=5)
        self.write(0, self.firmware.data[:p.boot_window_size])
        self.board = OT208Board(self)
        if p.dsp_policy == 'boot-peer':
            self.board.dsp_peer = VirtualDSPBootPeer(self.firmware.data,
                memory_read=self.read, patch_backing=self.board.config)
            self.trace('boot', 'virtual_dsp_boot_peer', classification='EMULATOR POLICY',
                       scope='validated boot-control exchange only; DSP ISA and algorithms unsupported')
            self.install_opaque_dsp_guard(OpaqueDSPBootWord(self.firmware.data,
                memory_read=self.diagnostic_memory_read, peer_snapshot=self.board.dsp_peer.snapshot,
                enabled=True))
        self.interrupts = InterruptController()
        self.external_interrupts = ExternalInterrupts(p.external_pin_levels)
        self.keypad = Keypad(on_change=self.keypad_changed)
        self._installing_boot_power = False
        self._pending_contact_irq = False
        self.native_key_events = deque(maxlen=256)
        self.native_key_event_count = 0
        self.native_security_calls = deque(maxlen=8)
        self.native_security_call_count = 0
        self.uarts = UARTController()
        self.rtc = RTCRegisters(reset_values={0x8021005C: p.power_cause})
        self.security = create_security_engine(p, self.firmware.data)
        if self.security.replay is not None:
            self.trace('boot', 'external_security_compatibility_replay',
                       classification='EMULATOR POLICY', authentic_plaintext='NOT ESTABLISHED',
                       cipher_algorithm='UNKNOWN', **self.security.replay.metadata())
        self.boot_power_installed = False
        self.boot_power_contact = None
        self.downloads = DownloadPorts()
        self.gpio = GPIO(p.gpio_input0, p.gpio_input1)
        self.frame_events = deque(maxlen=64)
        self.first_frame = None
        self.display = LCDFrameCapture(self.read, p.frame_width, p.frame_height, p.coordinate_bias,
                                       on_frame=self.frame_received)
        self.lcd = LCDController(self.capture_transfer if p.capture_frames else None)
        self.timers = GPTTimers(self.instruction_clock, instructions_per_tick=p.instructions_per_tick)
        self.tdma_clock = (TDMAClock(self.instruction_clock, instructions_per_qbit=p.tdma_divisor)
                           if p.variant == UNLOCKED_VARIANT else None)
        self.bsi = (BSIRegisters(boot_data=p.bsi_boot_data, boot_aux=p.bsi_boot_aux)
                    if p.variant == UNLOCKED_VARIANT else None)
        self.apc = APCRegisters() if p.variant == UNLOCKED_VARIANT else None
        self.afc = AFCRegisters() if p.variant == UNLOCKED_VARIANT else None
        self.bpi = BPIRegisters() if p.variant == UNLOCKED_VARIANT else None
        self.flash = NorFlash(p.manufacturer_id, p.device_id,
            writable_regions=((0x3A0000, 0x3F8000),) if p.variant == UNLOCKED_VARIANT else (),
            erase_sectors=NATIVE_ERASE_SECTORS if p.variant == UNLOCKED_VARIANT else (),
            secsi_regions=((0x100, unlocked_virtual_identity(self.firmware.data)),)
                if p.variant == UNLOCKED_VARIANT and p.nvram_policy == 'virtual' else (),
            secsi_policy='EMULATOR POLICY: virtual test identity from external native prefix and native check digit'
                if p.variant == UNLOCKED_VARIANT and p.nvram_policy == 'virtual' else None)
        self.flash_bus = FlashBus(self, self.flash) if p.nor_identification else None
        self.map_device(0x80010000, 0x1000, self.board, 'bootstrap remap controller')
        self.map_device(0x80040000, 0x1000, self.board, 'bootstrap unlock register')
        self.map_device(0x80000000, 0x1000, self.board, 'hardware identity')
        self.map_device(0x8000F000, 0x1000, self.board, 'hardware identity flags')
        self.map_device(0x80170000, 0x1000, self.board, 'observed mixed-width configuration')
        self.map_device(0x80200000, 0x1000, self.board, 'observed boot seed conversion')
        self.map_device(0x80500000, 0x1000, self.board, 'observed board initialization')
        self.map_device(0x80020000, 0x1000, self.board, 'native interrupt controller')
        if p.variant == UNLOCKED_VARIANT and p.startup_config:
            self.map_device(0x80030000, 0x1000, self.board, 'documented DMA configuration; transfers unsupported')
            self.map_device(0x80220000, 0x1000, self.board, 'bounded BSI data latches; transfers unsupported')
            self.map_device(0x80400000, 0x1000, self.board, 'bounded passive audio configuration; active operations unsupported')
            self.map_device(0x80410000, 0x1000, self.board, 'bounded passive BFE configuration; calibration and samples unsupported')
            self.map_device(0x80250000, 0x1000, self.board, 'passive APC mode configuration; DAC operations unsupported')
            self.map_device(0x80240000, 0x1000, self.board, 'AFC digital configuration/code; analog response unsupported')
            self.map_device(0x80230000, 0x1000, self.board, 'MCU-authored BPI digital configuration; RF events unsupported')
        self.map_device(0x80070000, 0x1000, self.board, 'observed I2C startup latches')
        for address in (0x50000000, 0x80300000, 0x80310000, 0x80320000):
            self.map_device(address, 0x1000, self.board, 'observed startup configuration')
        if self.board.dsp_peer is not None:
            self.map_device(0x58000000, 0x1000, self.board, 'virtual DSP boot-control peer; algorithms unsupported')
            self.map_device(0x60100000, 0x1000, self.board, 'guarded nonessential DSP boot word; other data unknown')
        for address in (0x6000F000, 0x60310000, 0x6800F000, 0x68310000):
            self.map_device(address, 0x1000, self.board, 'bounded native download port')
        self.map_device(0x80120000, 0x1000, self.board, 'observed GPIO configuration and straps')
        self.map_device(0x80110000, 0x1000, self.board, 'native keypad contacts')
        for address in (0x90000000, 0x90009000):
            self.map_device(address, 0x1000, self.board, 'native LCD controller and byte ports')
        for address in (0x80100000, 0x80150000, 0x80160000, 0x80210000, 0x80270000):
            self.map_device(address, 0x1000, self.board, 'observed peripheral startup controls')
        for address in (0x80130000, 0x80180000):
            self.map_device(address, 0x1000, self.board, 'native UART configuration and FIFOs')
        if p.assert_bootstrap:
            def check(uc, address, width, user):
                (assert_unlocked_bootstrap if p.variant == UNLOCKED_VARIANT else assert_bootstrap)(self)
            self.uc.hook_add(UC_HOOK_CODE, check,
                begin=p.image_base + 0x1450, end=p.image_base + 0x1450)
        key_observer_offset = 0x1F1B6 if p.variant == UNLOCKED_VARIANT else 0x1F0AA
        self.uc.hook_add(UC_HOOK_CODE, self.observe_native_key,
                         begin=p.image_base + key_observer_offset, end=p.image_base + key_observer_offset)
        assertion_offset = 0x1D3EAC if p.variant == UNLOCKED_VARIANT else 0x1D4108
        self.uc.hook_add(UC_HOOK_CODE, self.native_assertion,
                         begin=p.image_base + assertion_offset, end=p.image_base + assertion_offset)
        if self.variant_metadata is not None or self.firmware_sha256 == FIRMWARE_SHA256:
            security_entry = p.image_base + WRAPPERS[p.variant][0]
            self.uc.hook_add(UC_HOOK_CODE, self.observe_native_security,
                             begin=security_entry, end=security_entry)
        self.task_evidence = NativeTaskEvidence(self) if p.variant == UNLOCKED_VARIANT else None
        if self.task_evidence is not None:
            for task_pc in self.task_evidence.hook_pcs:
                self.uc.hook_add(UC_HOOK_CODE, self.observe_native_task, begin=task_pc, end=task_pc)
        self.queue_evidence = NativeQueueEvidence(self) if p.variant == UNLOCKED_VARIANT else None
        if self.queue_evidence is not None:
            for queue_pc in self.queue_evidence.hook_pcs:
                self.uc.hook_add(UC_HOOK_CODE, self.observe_native_queue, begin=queue_pc, end=queue_pc)
        self.trace('boot', 'profile', firmware_sha256=self.firmware_sha256,
                   settings=p.snapshot(), cpu_revision='UNKNOWN',
                   backend_policy='ARMv5+ compatible execution hypothesis')

    def read(self, address, size):
        opaque = getattr(self, 'opaque_dsp_word', None)
        if opaque is not None:
            opaque.check_functional_read(address, size)
        return super().read(address, size)

    def diagnostic_memory_read(self, address, size):
        """Inspect bytes without making unknown data a functional model input."""
        return super().read(address, size)

    def install_opaque_dsp_guard(self, guard):
        if self.opaque_dsp_word is not None:
            raise ValueError('An opaque DSP guard is already installed')
        self.opaque_dsp_word = guard
        self.opaque_sequence_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.observe_opaque_instruction)
        self._opaque_sequence_write_hook = None
        start, end = guard.unknown_range
        # ARM multiple-register accesses can cover64 bytes. Filter by overlap
        # in Python after this widened start range, including unaligned loads.
        self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_opaque_read, begin=start - 63, end=end - 1)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_opaque_write, begin=start - 63, end=end - 1)
        self.uc.hook_add(UC_HOOK_CODE, self.observe_opaque_fetch, begin=start - 3, end=end - 1)

    def arm_opaque_sequence(self):
        self.opaque_sequence_gate.arm()
        if self._opaque_sequence_write_hook is not None:
            raise Trap('Opaque native sequence write guard was already armed')
        self._opaque_sequence_write_hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_opaque_sequence_write)
        self.trace('boot', 'nonessential_opaque_dsp_word', **self.opaque_dsp_word.snapshot())

    def _check_opaque(self, check, *args, **kwargs):
        try:
            check(*args, **kwargs)
        except Trap as error:
            self.pending = ('trap', str(error))
            self.uc.emu_stop()

    def observe_opaque_instruction(self, uc, address, width, user):
        self._check_opaque(self.opaque_dsp_word.observe_instruction, address,
                           r0=self.cpu.reg(0), r1=self.cpu.reg(1))
        if not self.opaque_dsp_word.sequence_pending:
            self.opaque_sequence_gate.disarm()
            if self._opaque_sequence_write_hook is not None:
                self.uc.hook_del(self._opaque_sequence_write_hook)
                self._opaque_sequence_write_hook = None
            self.trace('boot', 'opaque_dsp_register_discarded', **self.opaque_dsp_word.snapshot())

    def observe_opaque_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_dsp_word.check_guest_read, address, width)

    def observe_opaque_write(self, uc, access, address, width, value, user):
        if not self.opaque_dsp_word.sequence_pending:
            self._check_opaque(self.opaque_dsp_word.observe_guest_write, address, width, value, pc=self.cpu.reg(15))

    def observe_opaque_sequence_write(self, uc, access, address, width, value, user):
        if self.opaque_dsp_word.sequence_pending:
            self._check_opaque(self.opaque_dsp_word.observe_guest_write, address, width, value, pc=self.cpu.reg(15))

    def observe_opaque_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_dsp_word.check_code_fetch, address, width)

    def queue_remap(self, operation):
        self.remap_pending = operation
        self.remap_gate.arm()

    def apply_remap(self, uc, address, size, user):
        self.remap_gate.disarm()
        operation, self.remap_pending = self.remap_pending, None
        if operation == 'begin':
            self.begin_remap()
        elif operation == 'finish':
            self.finish_remap()

    def begin_remap(self):
        p = self.profile
        self.uc.mem_protect(p.image_base, p.boot_window_size, UC_PROT_ALL)
        self.write(p.image_base, bytes([0xA5]) * p.boot_window_size)
        self.trace('memory', 'remap_staging', base=p.image_base, size=p.boot_window_size,
                   policy='virtual writable high window, low reset image retained')

    def finish_remap(self):
        p = self.profile
        copied = self.read(p.image_base, 0x174)
        self.assertion('native_reset_window_copy', copied == self.firmware.data[:0x174],
                       source=0, destination=p.image_base, size=0x174)
        self.memory.unmap(0)
        self.map_region(0, p.low_ram_size, 'firmware initialized low executable RAM', poison=0xA5)
        self.write(0, copied)
        self.write(p.image_base, self.firmware.data[:p.boot_window_size])
        self.uc.mem_protect(p.image_base, p.boot_window_size,
                            UC_PROT_ALL if p.nor_identification else UC_PROT_READ | UC_PROT_EXEC)
        if self.flash_bus:
            self.flash_bus.enabled = True
        self.map_region(p.ram_base, p.ram_size, 'bootstrap executable SRAM', poison=0xA5)
        self.trace('memory', 'remap_complete', control=3, copied_size=len(copied),
                   policy='low RAM and high read-only image; physical wiring unconfirmed')

    def run(self, max_quanta=1, *, quantum=None):
        if type(max_quanta) is not int or max_quanta <= 0:
            raise ValueError('Run budget must be positive')
        try:
            for _ in range(max_quanta):
                if self.profile.timers:
                    self.timers.advance()
                    self.publish_timer_irq()
                self.publish_keypad_irq()
                if self.profile.interrupts and self.interrupts.can_deliver:
                    if self.cpu.take_exception('irq'):
                        self.trace('cpu', 'native_irq_entry', pending=self.interrupts.pending,
                                   pc=self.cpu.reg(15))
                allowance = quantum or self.profile.quantum
                if self.profile.timers:
                    deadline = self.timers.instructions_until_timeout()
                    if deadline is not None:
                        if deadline <= 0:
                            raise Trap('GPT deadline must advance by at least one instruction')
                        allowance = min(allowance, deadline)
                result = super().run(1, quantum=allowance)
                if result != 'budget_exhausted':
                    return result
            return 'budget_exhausted'
        finally:
            if self.flash_bus:
                self.flash_bus.restore()

    def instruction_clock(self):
        # Pre-instruction admissions are deterministic virtual ticks, not cycles.
        return (self.instruction_meter.instruction_entries if self.instruction_meter is not None
                else self._instruction_entries)

    def capture_transfer(self, registers, command_state):
        self.display.transfer(registers, command_state, pc=self.cpu.reg(15))

    def frame_received(self, frame):
        frame.metadata['native_key_event_count'] = self.native_key_event_count
        self.frame_events.append(frame)
        if self.first_frame is None:
            self.first_frame = frame
            self.milestones['first_native_frame'] = True
            self.trace('assertion', 'first_native_frame', passed=True, **frame.metadata)
            if self.stop_at == 'first_native_frame':
                self.frame_gate.arm()
            if self.profile.release_boot_power and self.boot_power_contact is not None:
                self.keypad.release(self.boot_power_contact)
                self.trace('input', 'boot_power_released', contact=self.boot_power_contact,
                           policy='release held power contact after first native frame')
        self.trace('lcd', 'native_frame', **frame.metadata)

    def frame_boundary(self, uc, address, width, user):
        self.frame_gate.disarm()
        self.pending = ('stop', 'first_native_frame')
        uc.emu_stop()

    def drain_frames(self):
        frames = list(self.frame_events)
        self.frame_events.clear()
        return frames

    def ensure_boot_power(self):
        if not self.profile.boot_power or self.boot_power_installed:
            return
        if self.board.remap_state != 3:
            raise Trap('Power contact requires the native initialized key map')
        pointer = self.u32(0x42DD8)
        base = self.profile.image_base
        self.assertion('native_power_key_map', base <= pointer < pointer + 41 <= base + len(self.firmware.data),
                       pointer=pointer)
        table = self.read(pointer, 41)
        logical = table[40]
        try:
            contact = table[:35].index(logical)
        except ValueError as error:
            raise Trap('Native power key is absent from initialized matrix table') from error
        self.boot_power_installed = True
        self.boot_power_contact = contact
        self._installing_boot_power = True
        try:
            self.keypad.press(contact)
        finally:
            self._installing_boot_power = False
        self.trace('input', 'cold_boot_power_contact', contact=contact, native_logical=logical,
                   keymap_pointer=pointer, policy='held physical contact at power-on; firmware decides boot')

    def keypad_changed(self, contact, pressed):
        self.trace('input', 'contact', contact=contact, pressed=pressed,
                   pc=self.cpu.reg(15), source='virtual physical contact')
        if self.profile.keypad_irq and not self._installing_boot_power:
            self._pending_contact_irq = True

    def publish_keypad_irq(self):
        if not self._pending_contact_irq or not self.profile.interrupts:
            return
        line = self.native_irq_line(8)
        if line is None:
            return
        self.interrupts.request(line)
        self._pending_contact_irq = False
        self.trace('input', 'keypad_irq_requested', logical_source=8, hardware_line=line)

    def native_irq_line(self, logical):
        """Validate the inverse map produced by native boot; never seed it."""
        if not self.milestones.get('native_scatterload_complete'):
            return None
        map_offset = 0x22DA74 if self.profile.variant == UNLOCKED_VARIANT else 0x22DBD8
        table = self.firmware.data[map_offset:map_offset + 32]
        if len(table) != 32:
            raise Trap('Native interrupt map profile is incompatible with this image')
        expected = bytearray(32)
        for hardware, mapped_logical in enumerate(table):
            if mapped_logical >= 32:
                raise Trap('Native interrupt map profile is incompatible with this image')
            expected[mapped_logical] = hardware
        if self.read(0xE5D8, 32) != expected:
            return None  # Firmware has not installed its inverse mapping yet.
        return expected[logical]

    def publish_timer_irq(self):
        if not self.profile.interrupts:
            return
        line = self.native_irq_line(10)
        if line is not None:
            self.interrupts.set_level(line, self.timers.irq_asserted)

    def observe_native_key(self, uc, address, width, user):
        if self.read(address, 2) != b'\xA0\x47':
            raise Trap('Native UI-key observer opcode disproves this image profile')
        code = int.from_bytes(self.read(0x712BE, 2), 'little')
        kind = int.from_bytes(self.read(0x712C0, 2), 'little')
        if not 0 <= code < 21 or not 0 <= kind < 4:
            raise Trap('Native UI callback key fields are outside the observed table')
        handler = self.cpu.reg(4)
        expected = self.u32(0x7132C + 16 * code + 4 * kind)
        if kind == 3 and expected == 0:
            # Native original 0x0801F076..7E / unlocked 0x0801F182..8A.
            expected = self.u32(0x7132C + 16 * code)
        self.assertion('native_key_callback_table',
                       handler == expected,
                       code=code, kind=kind, handler=handler)
        self.native_key_event_count += 1
        event = dict(sequence=self.native_key_event_count, code=code, kind=kind,
                     handler=handler, pc=address, instruction=self.instruction_clock())
        self.native_key_events.append(event)
        self.trace('input', 'native_ui_key_callback', **event)

    def native_assertion(self, uc, address, width, user):
        fields = dict(pc=address, lr=self.cpu.reg(14),
                      arguments=[self.cpu.reg(n) for n in range(4)])
        self.trace('assertion', 'native_firmware_assertion', passed=False, **fields)
        raise Trap(f'Native firmware assertion at {address:#010x}; '
                   f'lr={fields["lr"]:#010x}, arguments={fields["arguments"]}')

    def observe_native_security(self, uc, address, width, user):
        fields = capture_native_security_call(self, address)
        self.native_security_call_count += 1
        fields['sequence'] = self.native_security_call_count
        self.native_security_calls.append(fields)
        self.trace('boot', 'native_security_operation', **fields)
        if hasattr(self.security, 'begin_native_call'):
            if self.profile.nvram_policy == 'virtual' and self.security.completed_provisioning:
                source_bytes, provenance = capture_native_nvram_context(self, fields)
                fields['nvram_provenance'] = provenance
                self.security.begin_native_call(fields, source_bytes=source_bytes,
                                                 provenance=provenance)
                self.trace('boot', 'native_virtual_nvram',
                           **self.security.nvram_operation.summary())
            else:
                self.security.begin_native_call(fields)

    def observe_native_task(self, uc, address, width, user):
        event = self.task_evidence.observe(address)
        self.trace('boot', 'native_task_boundary', **event)
        if not event['errors']:
            if event['kind'] == 'task_creation_return':
                self.milestones['native_task_creation'] = True
            elif event['kind'] == 'native_task_dispatch':
                self.milestones['native_task_dispatch'] = True
            elif event['kind'] == 'native_drvkbd_worker_entry':
                self.milestones['native_key_worker_entry'] = True

    def set_contact(self, contact, pressed):
        if type(pressed) is not bool:
            raise ValueError('Contact state must be boolean')
        return (self.keypad.press if pressed else self.keypad.release)(contact)

    def observe_native_queue(self, uc, address, width, user):
        previous = self.queue_evidence.counts['task_exchanges']
        event = self.queue_evidence.observe(address)
        if event is not None:
            self.trace('boot', 'native_queue_boundary', **event)
        if self.queue_evidence.counts['task_exchanges'] > previous:
            self.milestones['native_two_task_message_exchange'] = True
            self.trace('assertion', 'native_two_task_message_exchange', passed=True,
                       **self.queue_evidence.exchanges[-1])

    def diagnostic(self, result, error=None):
        return dict(machine='alcatel-ot208', result=result, error=error,
                    variant=self.profile.variant, variant_metadata=self.variant_metadata,
                    firmware_sha256=self.firmware_sha256,
                    settings=self.profile.snapshot(), registers=self.cpu.snapshot(),
                    recent_blocks=list(self.recent_blocks),
                    recent_mmio=list(self.board.accesses), milestones=self.milestones,
                    hardware=self.hardware_snapshot(), task='bootstrap', remap=self.board.remap_state,
                    flash=self.flash.snapshot(), seed_state=self.board.seed_state,
                    interrupts=self.interrupts.snapshot(), gpio=self.gpio.snapshot(),
                    downloads=self.downloads.snapshot(), lcd=self.lcd.snapshot(),
                    instruction_admissions=self.instruction_clock(), timers=self.timers.snapshot(),
                    tdma_clock=self.tdma_clock.snapshot() if self.tdma_clock is not None else None,
                    bsi=self.bsi.snapshot() if self.bsi is not None else None,
                    apc=self.apc.snapshot() if self.apc is not None else None,
                    afc=self.afc.snapshot() if self.afc is not None else None,
                    bpi=self.bpi.snapshot() if self.bpi is not None else None,
                    power_gates=self.board.power_gates.snapshot() if self.board.power_gates is not None else None,
                    dsp_patch=self.board.patch.snapshot() if self.board.patch is not None else None,
                    dsp_boot_peer=self.board.dsp_peer.snapshot() if self.board.dsp_peer is not None else None,
                    opaque_dsp_word=self.opaque_dsp_word.snapshot() if self.opaque_dsp_word is not None else None,
                    afe_configuration=self.board.afe.snapshot() if self.board.afe is not None else None,
                    bfe_configuration=self.board.bfe.snapshot() if self.board.bfe is not None else None,
                    analog_revision=self.board.analog_revision.snapshot() if self.board.analog_revision is not None else None,
                    conversions=self.board.conversions, keypad=self.keypad.snapshot(),
                    boot_power_contact=self.boot_power_contact,
                    external_interrupts=self.external_interrupts.snapshot(), uarts=self.uarts.snapshot(),
                    rtc=self.rtc.snapshot(), display=self.display.snapshot(), security=self.security.snapshot(),
                    native_key_event_count=self.native_key_event_count,
                    native_key_events=list(self.native_key_events),
                    native_security_call_count=self.native_security_call_count,
                    native_security_calls=list(self.native_security_calls),
                    native_tasks=self.task_evidence.snapshot() if self.task_evidence is not None else None,
                    native_queues=self.queue_evidence.snapshot() if self.queue_evidence is not None else None,
                    pending_contact_irq=self._pending_contact_irq)
