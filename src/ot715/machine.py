"""Original-instruction OT-715 boot on the vendor-neutral ARM core."""
from pathlib import Path
import struct
from unicorn import UC_HOOK_CODE, UC_HOOK_BLOCK, UC_MEM_WRITE_PROT, UcError
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.errors import Trap
from phoneemu.audio import HostAudio
from phoneemu.artifacts import device_artifact_root
from .hardware import IMAGE_BASE, VECTOR_OFFSET, CODE_ALIAS, VECTOR_TARGETS, BOOT_ENTRIES
from .devices import Devices
from .interrupts import InterruptController
from .irq_boundary import IRQBoundary
from .timers import Timers
from .serial import SerialFIFO
from .board_events import BoardEvents
from .dsp import DspControl
from .frame_timer import FrameTimer
from .audio import AudioControl
from .comparators import ComparatorBank
from .memory_ranges import MemoryRangeControl
from .aux_serial import AuxSerialPort
from .async_serial import AsyncSerialPort
from .input import Keypad
from .display import (OT715Display, LCDWriteBus, LCD_COMMAND_PORT,
                      LCD_DATA_PORT, LCD_PORT_PAGE_SIZE)
from .system import SystemControl
from .profile import OT715Profile
from .resources import inspect_directory
from .flash import NorFlash
from .flash_bus import FlashBus


class OT715Machine(CoreMachine):
    _wap_udp = None
    model_id = 'alcatel-ot715'
    def __init__(self, firmware, *, trace=None, stop_at=None, native_hooks='auto',
                 output_dir=None, profile=None, nvram=None, fresh_nvram=False,
                 read_only_nvram=False, audio_config=None, sparse_code_hooks=True,
                 elapsed_work_pacing=True, native_irq_gate=True,
                 native_poll_cache_enabled=True, native_repeat_writes=True):
        if type(elapsed_work_pacing) is not bool:
            raise ValueError('OT715 elapsed CPU-work pacing selection must be boolean')
        # Keep normal elapsed catch-up within the configured CPU opportunity.
        # Otherwise slow hosts repeatedly run frame/UI work before the native
        # main loop can advance its input epoch, permanently rejecting keys.
        # False retains the preceding policy for explicit diagnostic A/B runs.
        self.elapsed_work_pacing = elapsed_work_pacing
        if type(native_irq_gate) is not bool:
            raise ValueError('OT715 native IRQ-gate selection must be boolean')
        if type(native_poll_cache_enabled) is not bool:
            raise ValueError('OT715 native poll cache selection must be boolean')
        if type(native_repeat_writes) is not bool:
            raise ValueError('OT715 native repeated-write selection must be boolean')
        self.native_irq_gate = native_irq_gate
        self.native_poll_cache_enabled = native_poll_cache_enabled
        self.native_repeat_writes = native_repeat_writes
        self._input_trace = trace
        self._startup_settings = None
        # The launcher selects its startup policy separately from the raw machine.
        self.startup_optimization_mode = 'no-action'
        self.profile = profile or OT715Profile()
        super().__init__(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3,
                         registers=(None,) * 15 + (0,)), trace=trace,
                         stop_at=stop_at, native_hooks=native_hooks,
                         grouped_pending_hooks=True, sparse_code_hooks=sparse_code_hooks)
        self.time = 0
        self.host_clock = None
        # Shared host endpoints remain outside the two guest UARTs and states.
        self.at_interfaces = None
        self.timing_mode = 'auto'
        self._board_tick_debt = 0
        self._frame_service_depth = 0
        self._frame_return_pending = False
        self._frame_return_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self._frame_handler_returned)
        self.cpu.enable_exception_vectors()
        self.low_boot_alias = True
        self.remaps = 0
        self.tasks = []
        self._observed_task_entries = set()
        self._pending_task_creations = {}
        self._last_task = None
        self._pending_switch = None
        self._switch_target = None
        self.context_switches = 0
        self.load_image(firmware, format='raw', base=IMAGE_BASE)
        if nvram is not None and Path(nvram).resolve() == Path(firmware).resolve():
            raise ValueError('OT715 NVRAM state must not replace the firmware input')
        data = self.firmware.data
        self.resource_directory = inspect_directory(data)
        if len(data) < VECTOR_OFFSET + 0x1000 or len(data) > 0x600000:
            raise ValueError('OT715 image must include vectors at file+0x200000 and fit the initial 6 MiB map')
        if struct.unpack_from('<8I', data, VECTOR_OFFSET) != (0xE59FF018,) * 8:
            raise ValueError('OT715 raw image has no expected ARM vector table at file+0x200000')
        if struct.unpack_from('<8I', data, VECTOR_OFFSET + 32) != VECTOR_TARGETS:
            raise ValueError('OT715 raw image has an unsupported vector literal table')
        self.memory.map_shared(MemoryRegion(IMAGE_BASE, VECTOR_OFFSET, 'OT715 initialized RAM', 'rwx'))
        self.memory.write(IMAGE_BASE, data[:VECTOR_OFFSET])
        # Resource links at file+1fc014 use physical 03bfc014 -> 03bf0014.
        # This is NOR array storage, distinct from the mutable 030xxxxx RAM.
        self.memory.map_shared(MemoryRegion(0x03A00000, VECTOR_OFFSET,
                                           'OT715 physical flash resources', 'rwx'))
        self.memory.write(0x03A00000, data[:VECTOR_OFFSET])
        self.memory.map_shared(MemoryRegion(IMAGE_BASE + VECTOR_OFFSET, len(data)-VECTOR_OFFSET,
                                           'OT715 code and resources', 'rwx'))
        self.memory.write(IMAGE_BASE+VECTOR_OFFSET, data[VECTOR_OFFSET:])
        self.memory.map_alias(MemoryRegion(CODE_ALIAS, len(data)-VECTOR_OFFSET,
                                          'OT715 executable alias', 'rwx'), IMAGE_BASE+VECTOR_OFFSET)
        self.memory.map_alias(MemoryRegion(0, 0x1000, 'OT715 boot vector alias', 'rx'), IMAGE_BASE+VECTOR_OFFSET)
        # Original 03c3d2f0 clears through literal 03c485e8 + 0x40 = 0x60000.
        self.memory.map_shared(MemoryRegion(0x1000, 0x5F000, 'OT715 internal RAM', 'rwx', 0))
        # Original filesystem descriptor and formatter cover exactly fifteen
        # 64-KiB data sectors. Code/resources begin beyond this partition;
        # their erase geometry stays unknown and they remain protected.
        data_partition = ((0x03A00000, 0x03AF0000),)
        writable_ranges = self.profile.flash_writable_ranges
        if writable_ranges is None:
            writable_ranges = data_partition if self.profile.factory_resource_fallback else ()
        sector_regions = None
        if self.profile.factory_resource_fallback and self.profile.flash_sector_size is None:
            sector_regions = ((0x03A00000, 0x03AF0000, 0x10000),)
        self.flash = NorFlash(0x03A00000, len(data), initial=data,
                              sector_size=self.profile.flash_sector_size,
                              sector_regions=sector_regions, writable_ranges=writable_ranges,
                              path=nvram, fresh=fresh_nvram, read_only=read_only_nvram,
                              # Native data/30 writes start work in either policy.
                              # The uncalibrated device deadline is opt-in until
                              # full native boot/audio regressions establish it.
                              busy_reads=None if self.profile.nor_deadline_clock else 4,
                              trace=self.trace, context=self.context)
        self.flash_bus = FlashBus(self, self.flash, mappings=[
            (0x03A00000, len(data), 0x03A00000),
            (IMAGE_BASE+VECTOR_OFFSET, len(data)-VECTOR_OFFSET, CODE_ALIAS)])
        from .nor_wait import NorPollWait
        self.nor_poll_wait = NorPollWait(self)
        from .cyberpoint import install as install_cyberpoint
        install_cyberpoint(self)
        self.devices = Devices(self, trace_mmio=trace is not None and (
            getattr(trace, 'categories', None) is None or 'mmio' in trace.categories))
        self.devices.reset_values[0x0600080C] = (self.profile.cold_memory_flags, 4)
        self.system = SystemControl(reset_cause=self.profile.reset_cause, trace=self.trace,
                                    clock_control_reset=self.profile.clock_control_reset,
                                    clock_mode_reset=0 if self.profile.factory_resource_fallback else None,
                                    aux_control_reset=0 if self.profile.factory_resource_fallback else None,
                                    io_control_reset=0 if self.profile.factory_resource_fallback else None,
                                    misc_control_reset=0 if self.profile.factory_resource_fallback else None,
                                    context=self.context, code_reader=self.read)
        self.devices.route(0x06000000, 0x06000002, self.system)
        self.devices.route(0x06000004, 0x06000006, self.system)
        self.devices.route(0x06000008, 0x0600000A, self.system)
        self.devices.route(0x06000818, 0x0600081C, self.system)
        self.devices.route(0x0600081C, 0x0600081E, self.system)
        self.devices.route(0x06000810, 0x06000812, self.system)
        self.irq = InterruptController(trace=self.trace)
        self.irq_boundary = IRQBoundary(self)
        self.timers = Timers(irq=self.irq, trace=self.trace,
            free_counter_ratio=self.profile.free_counter_ratio if self.profile.factory_resource_fallback else 1,
            timer0_board_clock=self.profile.timer0_board_clock)
        self.board_events = BoardEvents(irq=self.irq, trace=self.trace, context=self.context,
                                        enabled=self.profile.factory_resource_fallback)
        adc_samples = None
        if self.profile.factory_resource_fallback:
            from .factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_ID_SAMPLE
            # Explicit OT-only virtual battery/ID and PROVISIONAL channel6
            # held at full scale. Its physical identity and idle polarity are
            # UNKNOWN; native acquisition and classification still execute.
            adc_samples = {0: ANALOG_BATTERY_SAMPLE, 2: ANALOG_ID_SAMPLE, 6: 1023}
            if self.profile.serial_cable:
                adc_samples[7] = 1023
        self.serial = SerialFIFO(trace=self.trace, context=self.context, adc_samples=adc_samples,
                                  board_status0=(0x40 if self.profile.serial_cable else 0)
                                    if self.profile.factory_resource_fallback else None,
                                  adc_irq=self.board_events.set_adc_line)
        self.dsp = DspControl(trace=self.trace, context=self.context,
                              offline=self.profile.factory_resource_fallback)
        self.frame_timer = FrameTimer(self.irq, trace=self.trace, context=self.context,
                                     code_reader=self.read,
                                     offline=self.profile.factory_resource_fallback, clock=self.dsp)
        self.audio = AudioControl(trace=self.trace, context=self.context,
                                  silent=self.profile.factory_resource_fallback)
        self.comparators = ComparatorBank(trace=self.trace, context=self.context)
        self.memory_ranges = MemoryRangeControl(trace=self.trace, context=self.context,
                             mask_reset=0 if self.profile.factory_resource_fallback else None)
        self.sim_card = None
        if self.profile.factory_resource_fallback:
            from phoneemu.sim_card import SimCard
            self.sim_card = SimCard(dict(inserted=self.profile.sim_inserted,
                                         operator_name=self.profile.sim_operator_name), self.trace)
        self.aux_serial = AuxSerialPort(trace=self.trace, context=self.context,
                                       offline=self.profile.factory_resource_fallback,
                                       card=self.sim_card,
                                       irq=lambda asserted: self.irq.set_line(8, asserted))
        self.async_serial = AsyncSerialPort(trace=self.trace, context=self.context,
                                           offline=self.profile.factory_resource_fallback,
                                           code_reader=self.read,
                                           irq_tx=lambda asserted: self.irq.set_line(27, asserted),
                                           irq_rx=lambda asserted: self.irq.set_line(26, asserted))
        self.wired_serial = AsyncSerialPort(trace=self.trace, context=self.context,
                                           offline=self.profile.factory_resource_fallback,
                                           code_reader=self.read,
                                           base=0x0600A000,
                                           irq_tx=lambda asserted: self.irq.set_line(25, asserted),
                                           irq_rx=lambda asserted: self.irq.set_line(24, asserted))
        self.serial_accessory_pins = None
        if self.profile.serial_cable:
            from .serial_accessory import SerialAccessoryPins
            self.serial_accessory_pins = SerialAccessoryPins(trace=self.trace, context=self.context,
                                                            enabled=True)
            # Original low7F12 consumes inverted UARTFR CTS/DSR. Native
            # C647E6 requires DSR before registering the AT receive callback;
            # the explicit virtual wired peer asserts CTS and DSR, not DCD.
            self.wired_serial.set_modem_inputs(3)
        self.keypad = Keypad(trace=self.trace,
                            irq=self.irq.set_line,
                            context=self.context)
        self.devices.route(0x06002800, 0x06002900, self.irq)
        self.devices.route(0x0600D000, 0x0600D020, self.timers)
        self.devices.route(0x06009800, 0x06009818, self.serial)
        self.devices.route(BoardEvents.STATUS, BoardEvents.STATUS + 2, self.board_events)
        for start, end in self.dsp.MMIO_RANGES:
            self.devices.route(start, end, self.dsp)
        for start, end in self.frame_timer.MMIO_RANGES:
            self.devices.route(start, end, self.frame_timer)
        for start, end in self.audio.MMIO_RANGES:
            self.devices.route(start, end, self.audio)
        for start, end in self.comparators.MMIO_RANGES:
            self.devices.route(start, end, self.comparators)
        for start, end in self.memory_ranges.MMIO_RANGES:
            self.devices.route(start, end, self.memory_ranges)
        for start, end in self.aux_serial.MMIO_RANGES:
            self.devices.route(start, end, self.aux_serial)
        for start, end in self.async_serial.MMIO_RANGES:
            self.devices.route(start, end, self.async_serial)
        for start, end in self.wired_serial.MMIO_RANGES:
            self.devices.route(start, end, self.wired_serial)
        if self.serial_accessory_pins is not None:
            for start, end in self.serial_accessory_pins.MMIO_RANGES:
                self.devices.route(start, end, self.serial_accessory_pins)
        for base in self.timers.BASES:
            self.devices.route(base, base + 0x18, self.timers)
        self.devices.route(0x06000820, 0x06000822, self.keypad)
        self.devices.route(0x06000824, 0x06000826, self.keypad)
        self.devices.route(0x06004014, 0x06004016, self.keypad)
        from .poll_cache import PollReadCache
        mapper = (self.cpu.native_hooks.map_repeated_counter_mmio if native_irq_gate and native_repeat_writes
                  else self.cpu.native_hooks.map_counter_mmio if native_irq_gate
                  else self.cpu.native_hooks.map_mmio)
        cached_bus = self.map_device(0x06000000, 0x10000, self.devices, 'OT715 peripheral bus',
                                    mapper=mapper, native_fragments=True)
        self.poll_reads = PollReadCache(self, cached_bus)
        self.poll_reads.enabled = self.poll_reads.supported and native_poll_cache_enabled
        from .board_poll import BoardPollWait
        self.board_poll = BoardPollWait(self)
        from .irq_gate_reads import IRQGateReads
        self.irq_gate_reads = (IRQGateReads(self, cached_bus,
            trace_irq=trace is not None and (getattr(trace, 'categories', None) is None
                                            or 'irq' in trace.categories),
            enabled=native_poll_cache_enabled) if native_irq_gate else None)
        self.devices._gate_reads = self.irq_gate_reads
        from .repeated_writes import RepeatedWrites
        self.repeat_writes = RepeatedWrites(self, cached_bus) if native_repeat_writes else None
        self.devices._repeat_writes = self.repeat_writes
        from .dsp_read_cache import DspReadCache
        self.dsp_read_cache = DspReadCache(self, cached_bus)
        from .snapshot_latch import SnapshotLatch
        self.snapshot_latch = SnapshotLatch(self, cached_bus)
        self.lcd_bus = LCDWriteBus(trace=self.trace, context=self.context)
        lcd_mappings = []
        for port in (LCD_COMMAND_PORT, LCD_DATA_PORT):
            lcd_mappings.append(self.map_device(port, LCD_PORT_PAGE_SIZE, self.lcd_bus,
                'OT715 LCD write port', mapper=self.cpu.native_hooks.map_passive_write_mmio,
                board_callbacks=True, native_fragments=True))
        for pc in BOOT_ENTRIES:
            self._code_hook(self._boot_entry, pc)
        self._code_hook(self._task_create, 0x03C4320C)
        self._code_hook(self._task_initialized, 0x03C432B8)
        self._code_hook(self._context_switch_start, 0x03C43138)
        self._code_hook(self._context_switch_installed, 0x03C43142)
        self._code_hook(self._resource_read, 0x03C2145A)
        # Catch-up must wait until the original status-draining handler returns.
        self._code_hook(self._frame_handler_enter, 0x61CC)
        self._code_hook(self._frame_handler_exit, 0x61F8)
        self.display = OT715Display(output_dir or getattr(trace, 'directory',
            device_artifact_root(self.model_id) / 'latest'), self.trace)
        # The shared sink owns host PCM playback/capture only. OT DSP endpoints
        # retain their own firmware protocol and do not derive status from it.
        # Short callback blocks let host channel transitions contain several
        # gain steps. This affects only host playback latency, never board time.
        self.host_audio = HostAudio({'keyclick_fallback': False, 'buffer_frames': 256,
                                    **(audio_config or {})},
                                   self.trace, self.display.output_dir)
        self._audio_resume_pending = False
        self.display.attach(self)
        self.lcd_bus.attach_display(self.display, selected_panel=lambda: self.u32(0x030005B0))
        self.factory_fallback = None
        self.packed_flash_bytes = None
        self.resource_write_probe = None
        self.flash_identity = {'enabled': False}
        self.power_idle = None
        self.startup_power_key = None
        self.ui_key_observer = None
        self.virtual_clock = None
        self.dsp_mailbox = None
        self.offline_dsp_sleep = None
        self.sound_diagnostics = None
        self.host_sound_cancel = None
        from .tone import IALTone
        self.ial_tone = IALTone(self)
        self.virtual_battery = None
        if self.profile.factory_resource_fallback:
            from .factory_resources import FactoryResourceFallback
            from .packed_flash import PackedFlashByteLoads
            from .power_idle import PowerIdle
            from .clock import VirtualClock
            from .dsp_mailbox import DspMailbox
            from .dsp_guard import DspMailboxGuard
            self.factory_fallback = FactoryResourceFallback(self)
            from .battery import VirtualBattery
            self.virtual_battery = VirtualBattery(self)
            from .flash_identity import configure_virtual_identity
            self.flash_identity = configure_virtual_identity(self)
            self.virtual_clock = VirtualClock(work_scale=self.profile.cpu_work_scale,
                                              slice_divisor=self.profile.cpu_slice_divisor)
            self.dsp_mailbox = DspMailbox(self.frame_timer, trace=self.trace,
                context=self.context, offline=True, guard=DspMailboxGuard(self))
            self.frame_timer.bind_command_ready(self.dsp_mailbox.command_ready)
            from .host_sound_cancel import NativeSoundCancelObserver
            self.host_sound_cancel = NativeSoundCancelObserver(self)
            from .dsp_sleep import OfflineDspSleep
            self.offline_dsp_sleep = OfflineDspSleep(self)
            for start, end in self.dsp_mailbox.MMIO_RANGES:
                self.devices.route(start, end, self.dsp_mailbox)
            self.packed_flash_bytes = PackedFlashByteLoads(self)
            from .resource_probe import ResourceWriteProbe
            self.resource_write_probe = ResourceWriteProbe(self)
            from .ui_keys import UIKeyObserver
            self.ui_key_observer = UIKeyObserver(self)
            if self.profile.sound_diagnostics:
                from .sound_diagnostics import SoundDiagnostics
                self.sound_diagnostics = SoundDiagnostics(self)
            self.power_idle = PowerIdle(self)
            self.dsp.idle_request = self.power_idle.request
            self.dsp.idle_restore = self.power_idle.resume_control
            self.dsp.shutdown_request = self.dsp_mailbox.guard.shutdown.request_power_cut
            if self.profile.auto_power_on:
                from .startup import StartupPowerKey
                self.startup_power_key = StartupPowerKey(self)
        self._last_execution_state = None
        if 'execution' in (getattr(trace, 'categories', None) or set()):
            self.uc.hook_add(UC_HOOK_BLOCK, self._execution_trace)
        from .text_input import NativeTextInput
        self.text_input = NativeTextInput(self)
        self.file_transfer = None
        self.snapshot_latch.finalize_routes()
        from .mailbox_reads import MailboxReads
        self.mailbox_reads = MailboxReads(self, cached_bus)
        from .lcd_writes import LCDWrites
        self.lcd_writes = LCDWrites(self, lcd_mappings, cached_bus)
        self.trace('bootstrap', 'image', sha256=self.firmware.sha256,
                   bytes=len(data), entry=0, mapping_confidence='STRONG INFERENCE')

    def _code_hook(self, observer, pc):
        def guarded(uc, address, size, data):
            try:
                observer(uc, address, size, data)
            except Exception as error:
                self.pending = ('trap', f'OT715 observer {observer.__name__} at {address:#010x}: {error}')
                uc.emu_stop()
        # These implementation-owned guards alter guest compatibility data or
        # host observations, never the DSP/action clock or snapshot registers.
        # External/debugger observers retain conservative invalidation.
        if getattr(observer, '__module__', '').startswith('ot715.'):
            guarded._phoneemu_callback_kind = 'board'
        return self.uc.hook_add(UC_HOOK_CODE, guarded, begin=pc, end=pc)

    def _resource_read(self, uc, address, size, data):
        record = self.cpu.reg(1)
        if (self.resource_directory['reason'] == 'erased linked record' and
                record == self.resource_directory['stop_address'] and
                self.read(record, 8) == b'\xff' * 8):
            self.trace('resource', 'missing_record', address=record, requested_tag=self.cpu.reg(6),
                       **self.context())
            self.pending = ('trap', f'OT715 resource blocker: original lookup at {address:#010x} '
                            f'requires tag {self.cpu.reg(6):#x}, but linked record {record:#010x} '
                            'is erased in the supplied image. The next native read would follow 0xffffffff.')
            uc.emu_stop()

    def context(self):
        pc, cpsr = self.cpu.execution_position()
        return dict(pc=pc, state='Thumb' if cpsr & 32 else 'ARM',
                    mode=cpsr & 31, emulated_time=getattr(self, 'time', 0),
                    time_unit='board phase ticks' if getattr(self, 'host_clock', None) is not None
                              else 'deterministic device ticks')

    def _boot_entry(self, uc, address, size, data):
        name = BOOT_ENTRIES[address]
        if address == 0x03C008A4:
            self.assertion('OT715_BOOT_SVC_STACK', self.cpu.reg(13) == 0x41520 and
                           self.cpu.cpsr & 0x3F == 0x33, **self.context())
            self.assertion('OT715_BOOT_FILL', self.read(0x414E0, 0x544) ==
                           b'\xaa' * 0x544)
        self.mark(name, **self.context())

    def _task_create(self, uc, address, size, data):
        call = dict(return_pc=self.cpu.reg(14) & ~1, sp=self.cpu.reg(13),
                    output=self.cpu.reg(1), descriptor=self.u32(self.cpu.reg(13)))
        call['entry'] = self.u32(call['descriptor'] + 8)
        call['record'] = None
        self._pending_task_creations[call['sp']] = call
        self.trace('task', 'create_enter', **{key: value for key, value in call.items() if key != 'record'},
                   **self.context())
        entry = call['entry'] & ~1
        if entry not in self._observed_task_entries:
            self._observed_task_entries.add(entry)
            self._code_hook(self._task_start, entry)
        def returned(uc, address, size, data):
            if self.cpu.reg(13) != call['sp']:
                return
            uc.hook_del(hook)
            self._pending_task_creations.pop(call['sp'], None)
            result = self.cpu.reg(0)
            handle = self.u32(call['output']) if result == 0 else None
            self.trace('task', 'create_return', result=result, handle=handle,
                       **{key: value for key, value in call.items() if key != 'record'}, **self.context())
            if result == 0:
                if call['record'] is None:
                    raise Trap('OT715 task create returned success without observed native context initialization')
                call['record']['handle'] = handle
        hook = self._code_hook(returned, call['return_pc'])

    def _task_initialized(self, uc, address, size, data):
        # Original create pushes nine registers and one local word. At B8 the
        # real 03C42A2C builder has returned, before enqueue/scheduling at CC;
        # the public create call can remain suspended until its task yields.
        call = self._pending_task_creations.get(self.cpu.reg(13) + 0x28)
        if call is None or self.cpu.reg(5) != call['descriptor']:
            raise Trap('OT715 task context initialization has no matching native create call')
        task = self.cpu.reg(4)
        frame = self.u32(task + 0x14)
        stack_base, stack_size = self.u32(task + 0x18), self.u32(task + 0x1C)
        if (stack_size < 0x28 or frame != stack_base + stack_size - 0x28 or
                self.u32(stack_base) != call['entry'] or
                self.u32(frame + 0x18) != stack_base or self.u32(frame + 0x24) != 0x03C4310D):
            raise Trap('OT715 native task context differs from its descriptor/stack/trampoline')
        if call['record'] is None:
            call['record'] = dict(tcb=task, handle=None, entry=call['entry'],
                                  stack_base=stack_base, stack_size=stack_size)
            self.tasks.append(call['record'])
        self.trace('task', 'context_initialized', **call['record'], **self.context())
        self.mark('MILESTONE_FIRST_TASK_CREATED', task=task, entry=call['entry'],
                  evidence='native context builder returned before enqueue')

    def _task_start(self, uc, address, size, data):
        current = self.u32(0x25D4)
        # 25D4 already names the bootstrap/idle TCB before task creation.
        # Require native switch installation and the original task trampoline,
        # whose BL/BX leaves LR=03C4311F, rather than just a nonzero global.
        created = any(task['tcb'] == current and task['entry'] & ~1 == address for task in self.tasks)
        dispatched = created and current != 0 and current == self._switch_target and self.cpu.reg(14) == 0x03C4311F
        if dispatched:
            stack_base = self.u32(current + 0x18)
            dispatched = (self.u32(stack_base) & ~1) == address
        self.trace('task', 'entry', task=current, native_dispatch=dispatched, **self.context())
        if dispatched:
            self.mark('MILESTONE_SCHEDULER_RUNNING', task=current, **self.context())

    def _context_switch_start(self, uc, address, size, data):
        self._pending_switch = (self.u32(0x25D4), self.cpu.reg(0))

    def _context_switch_installed(self, uc, address, size, data):
        current = self.u32(0x25D4)
        if self._pending_switch is None:
            return
        previous, requested = self._pending_switch
        self._pending_switch = None
        if current != requested:
            self.trace('task', 'switch_observation_mismatch', previous=previous,
                       requested=requested, installed=current, **self.context())
            return
        self._switch_target = current
        self.context_switches += 1
        self.trace('task', 'context_switch', previous=previous, current=current,
                   count=self.context_switches, **self.context())

    def _execution_trace(self, uc, address, size, data):
        state = self.cpu.cpsr & 0x3F
        if state != self._last_execution_state:
            self.trace('execution', 'state_transition', previous=self._last_execution_state,
                       cpsr=self.cpu.cpsr, **self.context())
            self._last_execution_state = state
        self.trace('execution', 'block', size=size, **self.context())

    def invalid(self, uc, access, address, size, value, data):
        if access == UC_MEM_WRITE_PROT and getattr(self, 'low_boot_alias', False) and address < 0x1000:
            # UNKNOWN physical remap mechanism. Stop/retry the first real RAM
            # store; original scatterload supplies all low code, never the host.
            self.pending = ('remap', address)
            uc.emu_stop()
            return False
        return super().invalid(uc, access, address, size, value, data)

    def _remap_low_ram(self):
        self.memory.unmap(0)
        self.memory.map_shared(MemoryRegion(0, 0x1000, 'OT715 low executable RAM', 'rwx', 0))
        self.low_boot_alias = False
        self.remaps += 1
        self.trace('bootstrap', 'low_ram_remap', confidence='TENTATIVE', **self.context())

    def _deliver_interrupts(self):
        """Arbitrate at a completed instruction boundary, without advancing time."""
        taken, sources = False, 0
        if self.irq.fiq_asserted:
            taken = self.cpu.take_exception('fiq')
            sources = self.irq.fiq_pending
        # A pending FIQ masked by CPSR.F must not suppress an IRQ that
        # CPSR.I permits. FIQ keeps priority whenever it is actually taken.
        if not taken and self.irq.irq_asserted:
            taken = self.cpu.take_exception('irq')
            sources = self.irq.irq_pending
        if taken:
            self.trace('irq', 'delivered', sources=sources, **self.context())
            if (sources & sum(1 << n for n in self.timers.SOURCES)
                    or (sources & (1 << self.frame_timer.TIMER_SOURCE)
                        and self.frame_timer.timer_pending)):
                self.mark('MILESTONE_FIRST_TIMER_IRQ', sources=sources)
            if sources & (1 << 2):
                self.mark('MILESTONE_FIRST_KEYPAD_IRQ', sources=sources)
        return taken

    def device_read(self, device, address, size):
        gate_reads = getattr(self, 'irq_gate_reads', None)
        if gate_reads is not None:
            gate_reads.flush()
        poll_reads = getattr(self, 'poll_reads', None)
        if poll_reads is not None:
            poll_reads.flush()
        if self.cpu.suppress_mmio_read:
            return 0
        boundary = getattr(self, 'irq_boundary', None)
        if boundary is not None:
            try:
                if boundary.before_read(address, size):
                    return 0  # Canceled load; no device access has happened yet.
            except Exception as error:
                self.pending = ('trap', f'OT715 IRQ gate boundary: {error}')
                self.uc.emu_stop()
                return 0
        value = super().device_read(device, address, size)
        if poll_reads is not None and device is self.devices and self.pending is None:
            poll_reads.observe(address, size, value)
        if gate_reads is not None and device is self.devices and self.pending is None:
            gate_reads.observe(address, size, value)
        if device is self.devices and self.pending is None:
            if (board_poll := getattr(self, 'board_poll', None)) is not None:
                board_poll.observe(address, size, value)
            if (dsp_reads := getattr(self, 'dsp_read_cache', None)) is not None:
                dsp_reads.observe(address, size, value)
            if (mailbox_reads := getattr(self, 'mailbox_reads', None)) is not None:
                mailbox_reads.observe(address, size, value)
        return value

    def device_write(self, device, address, size, value):
        if (gate_reads := getattr(self, 'irq_gate_reads', None)) is not None:
            # Publish earlier reads first. Only Devices.write clears this
            # bus's diagnostic repetitions; an independent LCD store does
            # not clear Devices._polls and must retain the same native counts.
            gate_reads.flush()
        poll_reads = getattr(self, 'poll_reads', None)
        if poll_reads is not None:
            poll_reads.flush()
        result = super().device_write(device, address, size, value)
        if self.pending is None and (lcd_writes := getattr(self, 'lcd_writes', None)) is not None:
            lcd_writes.after_write(device, address, size, value)
        if poll_reads is not None and device is self.devices and self.pending is None:
            poll_reads.after_write(address, size, value)
        if device is self.devices and self.pending is None:
            if (dsp_reads := getattr(self, 'dsp_read_cache', None)) is not None:
                dsp_reads.after_write(address, size, value)
            if (mailbox_reads := getattr(self, 'mailbox_reads', None)) is not None:
                mailbox_reads.after_write(address, size, value)
            if (latch := getattr(self, 'snapshot_latch', None)) is not None:
                latch.observe_write(address, size, value)
        return result

    def _run_cpu(self, instructions):
        boundary = getattr(self, 'irq_boundary', None)
        if boundary is not None:
            boundary.running = True
        gate_reads = getattr(self, 'irq_gate_reads', None)
        dsp_reads = getattr(self, 'dsp_read_cache', None)
        try:
            if gate_reads is not None:
                gate_reads.begin_slice()
            if dsp_reads is not None:
                dsp_reads.begin_slice()
            if (mailbox_reads := getattr(self, 'mailbox_reads', None)) is not None:
                mailbox_reads.before_cpu()
            if (poll_reads := getattr(self, 'poll_reads', None)) is not None:
                poll_reads.before_cpu()
            if (latch := getattr(self, 'snapshot_latch', None)) is not None:
                latch.before_cpu()
            if (lcd_writes := getattr(self, 'lcd_writes', None)) is not None:
                lcd_writes.before_cpu()
            self.cpu.run(instructions)
        finally:
            if (lcd_writes := getattr(self, 'lcd_writes', None)) is not None:
                lcd_writes.finish_cpu()
            if (latch := getattr(self, 'snapshot_latch', None)) is not None:
                latch.finish_cpu()
            if (mailbox_reads := getattr(self, 'mailbox_reads', None)) is not None:
                mailbox_reads.finish_cpu()
            if (poll_reads := getattr(self, 'poll_reads', None)) is not None:
                poll_reads.finish_cpu()
            if dsp_reads is not None:
                dsp_reads.end_slice()
            if gate_reads is not None:
                gate_reads.end_slice()
            if (poll_reads := getattr(self, 'poll_reads', None)) is not None:
                poll_reads.flush()
            if (nor_wait := getattr(self, 'nor_poll_wait', None)) is not None:
                nor_wait.flush()
            if (board_poll := getattr(self, 'board_poll', None)) is not None:
                board_poll.finish_cpu()
            if boundary is not None:
                boundary.running = False

    def configure_host(self, settings):
        """Apply host policies without changing model-owned hardware settings."""
        enabled = settings.get('native_poll_cache', True)
        if type(enabled) is not bool:
            raise ValueError('OT715 native poll cache selection must be boolean')
        self.timing_mode = settings.get('timing_mode', 'auto')
        self.native_poll_cache_enabled = enabled
        self.poll_reads.flush()
        self.poll_reads.enabled = self.poll_reads.supported and enabled
        if self.irq_gate_reads is not None:
            self.irq_gate_reads.set_enabled(enabled)
        if self.repeat_writes is not None:
            self.repeat_writes.rebind()
        self.text_input.set_enabled(settings.get('allow_any_input', False))

    def _frame_handler_enter(self, uc, address, size, data):
        if self.read(0x61CC, 2) == b'\xb0\xb5' and self.read(0x61F8, 2) == b'\xb0\xbd':
            self._frame_service_depth += 1

    def _frame_handler_exit(self, uc, address, size, data):
        if self._frame_service_depth and self.read(address, 2) == b'\xb0\xbd':
            self._frame_return_pending = True
            self._frame_return_gate.arm()

    def _frame_handler_returned(self, uc, address, size, data):
        # A later observer at the same POP is not its committed successor.
        if address == 0x61F8:
            return
        self._frame_return_gate.disarm()
        self._frame_return_pending = False
        self._frame_service_depth = max(0, self._frame_service_depth - 1)

    _frame_handler_returned._phoneemu_callback_kind = 'board'

    def _advance_devices(self, ui):
        from .pacing import PHASE_HZ, bounded_board_ticks
        from phoneemu.timing import HostTickClock
        waiting = bool(self.pending and self.pending[0] == 'device_wait')
        sleeping = bool(self.power_idle is not None and self.power_idle.sleeping)
        no_cpu_opportunity = waiting or self.elapsed_work_pacing and sleeping
        work_ticks = (self.virtual_clock.advance_slice(self.profile.ticks_per_quantum,
                                                      waiting=no_cpu_opportunity)
                      if self.virtual_clock else 0 if no_cpu_opportunity else self.profile.ticks_per_quantum)
        self.poll_reads.flush()
        if (gate_reads := getattr(self, 'irq_gate_reads', None)) is not None:
            gate_reads.flush()
        realtime = self._uses_elapsed_pacing(ui)
        if realtime and (self.frame_timer.enabled or self.host_clock is not None and self.host_clock.armed):
            if self.host_clock is None:
                self.host_clock = HostTickClock(PHASE_HZ)
            self._board_tick_debt += self.host_clock.advance(True)
            # Bound normal catch-up by the same fractional work-phase
            # accounting as deterministic execution. Host time cannot create
            # eight phases of foreground/IRQ work for one phase of CPU work.
            # Independent devices progress during real waits/sleep; no unused
            # CPU allowance is banked into a burst after wake-up.
            opportunity = (work_ticks if self.elapsed_work_pacing
                           and not waiting and not sleeping else None)
            board_ticks = bounded_board_ticks(self, self._board_tick_debt,
                                              work_ticks=opportunity)
            self._board_tick_debt -= board_ticks
        else:
            nor = self.flash.pending
            nor_wait = (self.profile.nor_deadline_clock and waiting
                        and self.pending[1].get('source') == 'nor'
                        and nor is not None and not nor.finished
                        and self.pending[1].get('due') == nor.ready_at
                        and nor.ready_at > self.flash.time)
            # A proved native busy load can yield CPU work while its independent
            # NOR deadline progresses. No CPU/calibration allowance is banked;
            # deterministic event steps still stop at intervening board causes.
            # Native command2 sleep also leaves peripherals running headlessly.
            # Giving a sleeping CPU zero work must not freeze its wake producer.
            board_ticks = (bounded_board_ticks(self, self.profile.ticks_per_quantum)
                           if nor_wait or self.elapsed_work_pacing and sleeping else work_ticks)
        self.time += board_ticks
        # Timer1/0910c retains CPU-work calibration time. Independent timer0 board
        # pacing changes only its domain, keeping the existing count policy,
        # native SIM continuation/IRQ path and the other comparators separate.
        self.timers.advance(board_ticks, compare_ticks=work_ticks)
        self.flash.advance(board_ticks)
        self.serial.advance(board_ticks)
        self.aux_serial.advance(board_ticks)
        self.async_serial.advance(board_ticks)
        self.wired_serial.advance(board_ticks)
        self.dsp.advance(board_ticks)
        if self.dsp_mailbox is not None:
            self.dsp_mailbox.advance(board_ticks)
        self.frame_timer.advance(board_ticks)
        if self.power_idle is not None:
            self.power_idle.advance(board_ticks)

    def _uses_elapsed_pacing(self, ui):
        return (self.profile.factory_resource_fallback and
                (self.timing_mode == 'realtime' or self.timing_mode == 'auto' and ui is not None))

    def run(self, max_quanta=1000, *, quantum=None, ui=None, transfer_session=None):
        quantum = self.profile.quantum if quantum is None else quantum
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('OT715 run budgets must be positive integers')
        if ui is not None and hasattr(ui, 'set_keypad_clock'):
            ui.set_keypad_clock(lambda: self.time * 3 / 5200, owner=self)
        shutdown = getattr(getattr(self.dsp_mailbox, 'guard', None), 'shutdown', None)
        if shutdown is not None and shutdown.powered_off:
            audio = getattr(self, 'host_audio', None)
            if audio is not None:
                audio.close()
            return 'powered_off'  # Reset replaces the powered phone; never resume its terminal branch.
        if self._audio_resume_pending:
            # State installation retires the previous phone's mixer first.
            # Reconstructing a candidate state must not touch its live audio.
            self._audio_resume_pending = False
            if self.dsp_mailbox is not None:
                self.dsp_mailbox.guard.sound_endpoint.resume_audio()
                self.dsp_mailbox.guard.melody_stream.resume_audio()
                self.dsp_mailbox.guard.vox_stream.resume_audio()
                self.dsp_mailbox.guard.key_sound_stream.resume_audio()
            self.ial_tone.resume_audio()
        for _ in range(max_quanta):
            self.host_audio.service()  # Reap silent host tails; no guest event/time.
            if ui and not ui.pump():
                return 'window_closed'
            if ui:
                action = ui.take_action()
                if action is not None:
                    return action
                self.text_input.set_enabled(getattr(ui, 'allow_any', self.text_input.enabled))
                for text in getattr(ui, 'take_text_input', lambda: [])():
                    outcome = self.text_input.queue_text(text)
                    if outcome['rejected']:
                        ui.set_notice(outcome['rejected'][0]['reason'])
            if getattr(self, 'at_interfaces', None) is not None:
                self.at_interfaces.poll()
            self.pending = None
            if self.file_transfer is None or not (self.file_transfer.work or self.file_transfer.wake):
                self.text_input.maybe_start()
            self.nor_poll_wait.begin_slice(cooperative=self.profile.nor_deadline_clock)
            elapsed = self._uses_elapsed_pacing(ui) and (
                self.frame_timer.enabled or self.host_clock is not None and self.host_clock.armed)
            self.poll_reads.begin_slice(cooperative=elapsed)
            self.board_poll.begin_slice(elapsed=elapsed)
            error = None
            try:
                if self.text_input.active or self.power_idle is None or not self.power_idle.sleeping:
                    instructions = (self.virtual_clock.next_budget(quantum, self.system.clock_control)
                                    if self.virtual_clock else quantum)
                    self._run_cpu(instructions)
            except UcError as exc:
                error = exc
            finally:
                self.flash_bus.restore()
            if self.pending and self.pending[0] == 'remap':
                self._remap_low_ram()
                continue
            if self.pending:
                kind, value = self.pending
                if kind == 'stop':
                    return value
                if kind == 'host_text_return':
                    self.text_input.on_return()
                elif kind == 'host_file_transfer':
                    self.file_transfer.on_boundary()
                elif kind == 'host_file_wake':
                    self.file_transfer.on_wake()
                elif kind not in ('idle', 'irq_gate', 'device_wait'):
                    raise Trap(value)
            if error:
                raise Trap(f'OT715 CPU {error}: {self.cpu.snapshot()}') from error
            if self.pending and self.pending[0] == 'irq_gate':
                # The first attempt stopped before touching the controller.
                # Execute the original single load once, then arbitrate at
                # its committed successor before normal device advancement.
                # This may shorten a slice; it creates no second device tick.
                self.irq_boundary.finish()
                self._deliver_interrupts()
                if self.pending and self.pending[0] == 'stop':
                    return self.pending[1]
            self.quanta += 1
            self._advance_devices(ui)
            if self._wap_udp is not None:
                self._wap_udp.advance()
            self._deliver_interrupts()
            self.display.refresh_surface()
            if self.file_transfer is not None:
                self.file_transfer.tick()
            if self.quanta % self.profile.frame_interval == 0:
                self.display.capture_if_dirty(self.read)
                if ui:
                    if transfer_session is not None:
                        transfer_session.after_run('budget_exhausted')
                    ui.present()
            if self.pending and self.pending[0] == 'stop':
                return self.pending[1]
        return 'budget_exhausted'

    def snapshot(self):
        self.poll_reads.flush()
        if (gate_reads := getattr(self, 'irq_gate_reads', None)) is not None:
            gate_reads.flush()
        return dict(machine='alcatel-ot715', firmware_sha256=self.firmware.sha256,
                    profile=self.profile.snapshot(),
                    resource_directory=self.resource_directory,
                    factory_resources=(self.factory_fallback.snapshot() if self.factory_fallback
                                       else {'active': False}),
                    virtual_battery=(self.virtual_battery.snapshot() if self.virtual_battery
                                     else {'enabled': False}),
                    packed_flash_bytes=(self.packed_flash_bytes.snapshot() if self.packed_flash_bytes
                                        else {'enabled': False}),
                    resource_write_probe=(self.resource_write_probe.snapshot()
                                          if self.resource_write_probe else {'enabled': False}),
                    cpu=self.cpu.snapshot(), quanta=self.quanta, time=self.time,
                    host_pacing=dict(mode=self.timing_mode, pending_board_ticks=self._board_tick_debt,
                                     clock=self.host_clock.snapshot() if self.host_clock else None,
                                     elapsed_work_pacing=self.elapsed_work_pacing,
                                     work_policy=('board catch-up bounded by CPU phase allowance; '
                                                  'wait/sleep advance independent devices without work credit'
                                                  if self.elapsed_work_pacing else
                                                  'legacy diagnostic elapsed catch-up independent of CPU batches')),
                    polling_cache=self.poll_reads.snapshot(),
                    irq_gate_reads=(self.irq_gate_reads.snapshot() if self.irq_gate_reads is not None
                                    else {'enabled': False}),
                    milestones=self.milestones, remaps=self.remaps,
                    tasks=self.tasks, context_switches=self.context_switches,
                    display=self.display.snapshot(), lcd_bus=self.lcd_bus.snapshot(),
                    text_input=self.text_input.snapshot(),
                    flash=self.flash.snapshot(),
                    nor_poll_wait=self.nor_poll_wait.snapshot(),
                    flash_identity=dict(self.flash_identity),
                    recent_blocks=list(self.recent_blocks), devices=self.devices.snapshot(),
                    irq=self.irq.snapshot(), timers=self.timers.snapshot(),
                    irq_boundary=self.irq_boundary.snapshot(),
                    system=self.system.snapshot(), serial=self.serial.snapshot(), dsp=self.dsp.snapshot(),
                    board_events=self.board_events.snapshot(),
                    dsp_mailbox=self.dsp_mailbox.snapshot() if self.dsp_mailbox else {'offline': False},
                    offline_dsp_sleep=(self.offline_dsp_sleep.snapshot() if self.offline_dsp_sleep
                                       else {'enabled': False}),
                    frame_timer=self.frame_timer.snapshot(),
                    power_idle=self.power_idle.snapshot() if self.power_idle else {'enabled': False},
                    startup_power_key=(self.startup_power_key.snapshot() if self.startup_power_key
                                       else {'enabled': False}),
                    ui_key_observer=(self.ui_key_observer.snapshot() if self.ui_key_observer
                                     else {'active': False}),
                    virtual_clock=dict(enabled=self.virtual_clock is not None,
                        cpu_selector=self.system.clock_control & 0x70,
                        policy='provisional CPU work per device tick: selector0=1x, selector10=6x',
                        work=(self.virtual_clock.snapshot() if self.virtual_clock else None),
                        limitation='quantum timing; physical frequency/selector encoding UNKNOWN'),
                    audio=self.audio.snapshot(), host_audio=self.host_audio.snapshot(),
                    ial_tone=self.ial_tone.snapshot(),
                    sound_diagnostics=(self.sound_diagnostics.snapshot() if self.sound_diagnostics
                                       else {'enabled': False}),
                    host_sound_cancel=(self.host_sound_cancel.snapshot() if self.host_sound_cancel
                                       else {'enabled': False}),
                    comparators=self.comparators.snapshot(),
                    memory_ranges=self.memory_ranges.snapshot(), aux_serial=self.aux_serial.snapshot(),
                    sim=self.sim_card.snapshot() if self.sim_card is not None else {'enabled': False},
                    async_serial=self.async_serial.snapshot(),
                    wired_serial=self.wired_serial.snapshot(),
                    serial_accessory_pins=(self.serial_accessory_pins.snapshot()
                                           if self.serial_accessory_pins else None),
                    at_interfaces=(self.at_interfaces.snapshot() if self.at_interfaces else None))
