"""Original OT-756 reset and scatterload with model-owned board I/O."""
from collections import deque
from dataclasses import replace
from pathlib import Path

from unicorn import UC_HOOK_CODE, UcError
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from .board import Board, POLICY as BOARD_POLICY
from .firmware import VECTOR_OFFSET, load_ot756
from .profile import OT756Profile
from .flash import NorFlash
from .battery_factory import build_overlay
from .flash_execute import FlashExecute
from .lcd import DATA_BASE as LCD_DATA_BASE, DATA_SIZE as LCD_DATA_SIZE
from .rom_library import IMPORTS as ROM_LIBRARY_IMPORTS, RomLibrary
from .rom_gif import GifLibrary
from .rom_jpeg import JpegLibrary
from .gif_abi import ARM_IMPORT_SITES as GIF_IMPORT_SITES
from .jpeg_abi import APIS as JPEG_IMPORT_SITES
from .nor_byte_tail import CASES as NOR_BYTE_TAIL_CASES, NorByteTail
from .nor_property import NorPropertyService, SITE as NOR_PROPERTY_SITE
from .runtime_overlay import map_overlay
from . import debug_channel, card_channel_pulse, ui_leaf_type, image_widget, java_heap, openwave_heap

ROM_BASE, ROM_OFFSET, ROM_SIZE = 0x03800000, 0x800000, 0x800000
LOW_RAM_END = 0x60000  # Native heap clear 03B6AA14: 3C408 + 23BF8, exclusive.
MAIN_RAM_END = 0x033CEBB8
POLICY = 'ot756-bounded-reset-scatter-v1'
MAX_ZERO_WORK_YIELDS = 32

# Exact dispatch sites only; opcode-based ARM debug instructions, active
# decoder returns and whole-cycle poll witnesses retain their general paths.
INSTRUCTION_SITES = frozenset((0x16E5A, 0x16E5C, 0x16E5E, 0x16BEE, 0x16BF0,
    0x16BF2, 0x03B48F5C, 0x03B6AE38, NOR_PROPERTY_SITE, image_widget.SITE)) | (
    ROM_LIBRARY_IMPORTS.keys() | GIF_IMPORT_SITES.keys() | JPEG_IMPORT_SITES.keys() | NOR_BYTE_TAIL_CASES.keys())
COPY_RANGES = ((0, 0xC00000, 0x4F4), (0x033C9958, 0xFF731C, 0x5260),
               (0x3200, 0xFEFF54, 0xEC), (0xD0C8, 0xFCC624, 0x1B17C))
CLEAR_RANGES = ((0x033C12E0, 0x033C12FC), (0x032A680C, 0x033C12E0),
                (0x03000000, 0x0329BC18), (0x32E3C, 0x3AABC), (0x600, 0x2FB4))
MILESTONES = ('RESET_VECTOR', 'RESET_HANDLER', 'RUNTIME_RELOCATION', 'KERNEL_ENTRY',
              'STARTUP_ADMISSION', 'LCD_STARTUP_FRAME', 'POWER_OFF')


class OT756Machine(CoreMachine):
    model_id = 'alcatel-ot756'
    _wap_udp = None

    def __init__(self, firmware, profile=None, *, trace=None, output=None,
                 nvram=None, read_only=False, fresh=False, stop_at=None, sim_inserted=False, audio_config=None,
                 sparse_code_hooks=False):
        if type(sim_inserted) is not bool:
            raise ValueError('OT756 SIM presence requires an exact boolean')
        self.profile = profile or OT756Profile()
        if not isinstance(self.profile, OT756Profile):
            raise ValueError('OT756 requires its own profile')
        if stop_at is not None and stop_at not in MILESTONES:
            raise ValueError('Unknown OT756 stop milestone: ' + str(stop_at))
        self.output = Path(output or 'artifacts/devices/alcatel-ot756/latest')
        storage_path = Path(nvram) if nvram is not None else self.output / 'ot756.nv'
        self.remapped = False
        self.irq_entries = 0
        self.startup_contact_phase = 'held' if self.profile.hold_startup_contact else 'unused'
        self.halted = None
        self.requested_instructions = 0
        self.instruction_entries = 0
        self.last_instruction = None
        self.recent_instructions = deque(maxlen=32)
        self._last_cpu_before = None
        self._frame_poll_run = None  # Excluded host-only native budget witness.
        self.startup_settings_mode = None
        self._startup_settings = None
        from .instruction_observer import available as native_observer_available
        super().__init__(CPUModel('TI925T', clock_hz=None),
            reset_state=ResetState(cpsr=0xD3, registers=(None,) * 15 + (0,)),
            trace=trace, native_hooks='auto', stop_at=stop_at, sparse_code_hooks=sparse_code_hooks,
            callback_barriers=native_observer_available())
        self.load_image(firmware, loader=load_ot756)
        if storage_path.resolve() == self.firmware.path.resolve() or (
                storage_path.exists() and storage_path.samefile(self.firmware.path)):
            raise ValueError('OT756 storage path aliases the external firmware')
        self.flash = NorFlash(self.firmware.data, path=storage_path, read_only=read_only, fresh=fresh,
                              factory_overlay=build_overlay(self.firmware.data,
                                                            self.profile.virtual_full_battery))
        self.memory.map_shared(MemoryRegion(ROM_BASE, ROM_SIZE, 'OT756 original NOR array', 'rx'))
        self.memory.write(ROM_BASE, self.firmware.data[ROM_OFFSET:])
        self.memory.map_alias(MemoryRegion(0, 0x1000, 'OT756 virtual reset ROM window', 'rx'),
                              0x03C00000)
        self.memory.map_shared(MemoryRegion(0x1000, LOW_RAM_END - 0x1000, 'OT756 low runtime RAM', 'rwx', 0))
        self.memory.map_shared(MemoryRegion(0x03000000, MAIN_RAM_END - 0x03000000,
                                    'OT756 observed scatter RAM extent', 'rwx', 0))
        map_overlay(self)
        # Lower bank includes protected calibration/algorithm bytes. All its
        # query/status/array modes remain bus-owned, with no RAM-store side effect.
        self.flash_execute = FlashExecute(self)
        self.board = Board(self)
        from .sound import configure_host
        configure_host(self,audio_config)
        self.board.card_channel_transport.set_inserted(sim_inserted)
        self.rom_library = RomLibrary(self)
        self.gif_library = GifLibrary(self)
        self.jpeg_library = JpegLibrary(self)
        self.nor_byte_tail = NorByteTail(self)
        self.nor_property = NorPropertyService(self)
        if self.profile.hold_startup_contact:
            self.board.keypad.set_contact(4, 2, True)
        # The mapped status page is still strict per address/access context.
        # It does not expose an external command/data aperture.
        self._lcd_transport = None
        for base, size in ((0x02000000, 0x1000), (0x06000000, 0x10000),
                           (0x02400000, 0x1000), (LCD_DATA_BASE, LCD_DATA_SIZE)):
            if base == LCD_DATA_BASE and self.cpu.native_hooks.fragment_transport_available:
                # The architectural store still reaches Board/LCD at its
                # original width. Only matching backend fragments stay in C.
                self._lcd_transport = self.map_device(base, size, self.board,
                    'OT756 strict board I/O', mapper=self.cpu.native_hooks.map_mmio,
                    native_fragments=True)
            else:
                self.map_device(base, size, self.board, 'OT756 strict board I/O')
        # A strict virtual input, not an extension of ordinary/scatter RAM.
        self.map_device(ui_leaf_type.PAGE_BASE, ui_leaf_type.PAGE_SIZE, self.board,
                        ui_leaf_type.PAGE_NAME)
        if self.profile.virtual_external_port:
            for base in (0x02080000, 0x02100000, 0x02180000):
                self.map_device(base, 0x1000, self.board, 'OT756 guarded virtual external link')
        from .instruction_observer import install as install_instruction_observer
        self._instruction_observer = install_instruction_observer(self)
        self.cpu.enable_exception_vectors()
        if self.profile.fast_nor:
            self.flash_execute.set_fast_nor(True)
        self._java_heap_hooks = ()
        self._openwave_heap_hooks = ()
        if self.profile.large_java_heap:
            java_heap.install(self)
        if self.profile.large_openwave_heap:
            openwave_heap.install(self)
        self.java_heap_used = self.openwave_heap_used = False
        self._watch_heap_use(java_heap.LAUNCH_CALL, 'java_heap_used')
        self._watch_heap_use(openwave_heap.MAIN_INIT, 'openwave_heap_used')

    def _watch_heap_use(self, address, field):
        def entered(uc, _address, _width, _data):
            setattr(self, field, True)
            uc.hook_del(hook)

        hook = self.uc.hook_add(UC_HOOK_CODE, entered, begin=address, end=address)

    def heap_requires_restart(self, name):
        if name == 'large_java_heap':
            return self.java_heap_used or java_heap.cached(self) != (0, 0)
        if name == 'large_openwave_heap':
            return self.openwave_heap_used or (self.remapped and self.u32(openwave_heap.HEAP) != 0)
        raise ValueError('Unknown OT756 heap option')

    def set_fast_nor(self, enabled):
        """Change future flash polls at a host boundary without resetting the guest."""
        if self._frame_poll_run is not None or self.device_transaction is not None:
            raise ValueError('Fast NOR can only change between native CPU opportunities')
        profile = replace(self.profile, fast_nor=enabled)
        self.flash_execute.set_fast_nor(profile.fast_nor)
        self.profile = profile

    def set_large_java_heap(self, enabled):
        """Change the dedicated JBlend mapping when its launch buffer is idle."""
        profile = replace(self.profile, large_java_heap=enabled)
        if profile.large_java_heap == self.profile.large_java_heap:
            return
        if self._frame_poll_run is not None or self.device_transaction is not None:
            raise ValueError('Change the Java heap between native CPU opportunities')
        if java_heap.cached(self) != (0, 0):
            raise ValueError('Close the Java application before changing the heap size')
        if enabled:
            java_heap.install(self)
        else:
            java_heap.uninstall(self)
        self.profile = profile

    def set_large_openwave_heap(self, enabled):
        """Stage or remove the optional arena before original initialization."""
        profile = replace(self.profile, large_openwave_heap=enabled)
        if profile.large_openwave_heap == self.profile.large_openwave_heap:
            return
        if self.heap_requires_restart('large_openwave_heap'):
            raise ValueError('Reboot the phone to change the initialized Openwave heap')
        if self._frame_poll_run is not None or self.device_transaction is not None:
            raise ValueError('Change the Openwave heap between native CPU opportunities')
        if enabled:
            openwave_heap.install(self)
        else:
            openwave_heap.uninstall(self)
        self.profile = profile

    def context(self):
        cpsr = self.cpu.cpsr
        return dict(pc=self.cpu.reg(15), cpsr=cpsr, mode=cpsr & 31,
                    state='Thumb' if cpsr & 0x20 else 'ARM', lr=self.cpu.reg(14),
                    sp=self.cpu.reg(13))

    def device_read(self, device, address, size):
        if device is getattr(self, 'flash', None) and not self.cpu.suppress_mmio_read:
            self.board._record('nor_read', address, size)
        return super().device_read(device, address, size)

    def device_write(self, device, address, size, value):
        if device is getattr(self, 'flash', None):
            self.board._record('nor_write', address, size, value)
        return super().device_write(device, address, size, value)

    def bus_write(self, device, address, size, value):
        if self.flash_execute.suppress_crossing(device, address, size):
            return
        return super().bus_write(device, address, size, value)

    def mapped_write(self, device, address, size, value):
        if self.flash_execute.suppress_crossing(device, address, size, fragment=True):
            return
        return super().mapped_write(device, address, size, value)

    def _instruction(self, uc, address, width, data):
        if self.pending and self.pending[0] in ('nor_execute_retry', 'trap'):
            return
        if (address == 0x03B4B532 and not self.milestones.get('LCD_STARTUP_FRAME')
                and self.board.lcd.registers.get(7) == 0x37
                and self.board.lcd.gram_written_count == 128*160):
            lcd = self.board.lcd
            if (self.cpu.cpsr & 0x3F != 0x33 or width != 2
                    or self.last_instruction != (0x03B4B4E2, 2)
                    or not all(self.milestones.get(name) for name in
                               ('RUNTIME_RELOCATION', 'KERNEL_ENTRY', 'STARTUP_ADMISSION'))
                    or lcd.projection_issue is not None or lcd.registers.get(5) != 0x1230
                    or lcd.registers.get(0x16) != 0x7F00 or lcd.registers.get(0x17) != 0x9F00
                    or self.u32(0x55B0) != 0x03BBBC4C or self.u32(0x0315F670) != 0x02FFDD80
                    or self.read(0x55BA, 2) != b'\0\0' or self.read(0x031683A7, 1) != b'\1'
                    or any(self.read(start, size) != self.firmware.data[start-0x03000000:start-0x03000000+size]
                           for start, size in ((0x03B4B4B2, 0x84), (0x03B4B77C, 0x0C),
                                               (0x03BBAE7C, 0x20)))):
                raise Trap('OT756 native LCD startup-frame boundary guard failed')
            self.mark('LCD_STARTUP_FRAME', evidence='native panel-on retirement and complete native-written GRAM',
                      projection='virtual logical RGB565; physical panel wiring unknown', **self.context())
            if self.pending and self.pending[0] == 'stop':
                return
        if address == 0x03B427B0 and self.board.power.phase == 'off':
            if (self.cpu.cpsr & 0x3F != 0x33 or width != 2
                    or self.read(address, 2) != self.firmware.data[0xB427B0:0xB427B2]):
                raise Trap('OT756 native power-off boundary guard failed')
            self.mark('POWER_OFF', evidence='native command and permanent-loop entry', **self.context())
            self.pending = ('stop', 'POWER_OFF')
            uc.emu_stop()
            return
        # Pending causes and gate depth are plain board data. Avoid a backend
        # CPSR read on the common quiet path; still arbitrate every instruction.
        if (self.board.interrupts.depth == 0 and self.board.interrupts.pending_irq
                and self.board.interrupts.eligible_irq(self.cpu.cpsr)):
            self.pending = ('irq', None)
            uc.emu_stop()
            return
        witness = self.flash_execute._poll_witness
        if (width == 4 or address in INSTRUCTION_SITES or witness.active
                or 0x03B5E6C2 <= address < 0x03B5E6E4 or 0x3C6D2 <= address < 0x3C778
                or self.jpeg_library.active is not None or self.gif_library.active is not None):
            if 0x03B5E6C2 <= address < 0x03B5E6E4:
                from .free_counter_delay import poll_yield_boundary
                if poll_yield_boundary(self, address, width):
                    uc.emu_stop()
                    return
            if (witness.active or (0x3C6D2 <= address < 0x3C778
                                   and self.profile.virtual_epoch_policy == 'instruction-budget')):
                if witness.observe(self.flash_execute, address, width):
                    uc.emu_stop()
                    return
            if address in (0x16E5A,0x16E5C,0x16E5E):
                from .frame_clock import Source1PeriodicClock
                clock=self.board.frame_clock
                if type(clock) is Source1PeriodicClock and clock.poll_yield_boundary(address,width):
                    uc.emu_stop()
                    return
            if address in (0x16BEE,0x16BF0,0x16BF2):
                from .source0_timer import Source0TimerIRQ
                timer=self.board.source0_timer
                if type(timer) is Source0TimerIRQ and timer.poll_yield_boundary(address,width):
                    uc.emu_stop()
                    return
            if address == 0x03B48F5C and not self.milestones.get('STARTUP_ADMISSION'):
                observed = self._observe_startup_admission(width)
                if observed and self.pending and self.pending[0] == 'stop':
                    return
            # Code-hook stops precede the original instruction. The replay path
            # changes mappings only, retains all registers, then retries this STM.
            if address == 0x03B6AE38 and self.cpu.reg(2) == 0 and not self.remapped:
                if not self.profile.virtual_reset_remap:
                    self.pending = ('trap', 'OT756 physical remap unresolved; virtual policy disabled')
                else:
                    self._validate_remap()
                    self._last_cpu_before = self.cpu.snapshot()
                    self.pending = ('remap', None)
                uc.emu_stop()
                return
            if width == 4 and debug_channel.recognizes(self, address, width):
                prepared = debug_channel.prepare(self, address, width)
                self.pending = ('debug_channel', prepared)
                uc.emu_stop()
                return
            if address == NOR_PROPERTY_SITE:
                prepared = self.nor_property.prepare(address, width)
                if prepared is not None:
                    self.pending = ('nor_property', prepared)
                    uc.emu_stop()
                    return
            if address == image_widget.SITE:
                prepared = image_widget.prepare(self, address, width)
                if prepared is not None:
                    self.pending = ('image_widget_layout', prepared)
                    uc.emu_stop()
                    return
            if address in JPEG_IMPORT_SITES or (self.jpeg_library.active is not None
                                               and self.jpeg_library.recognizes(address)):
                prepared = self.jpeg_library.prepare(address, width)
                if prepared is not None:
                    self.pending = ('rom_jpeg', prepared)
                    uc.emu_stop()
                    return
            if address in GIF_IMPORT_SITES or (self.gif_library.active is not None
                                              and self.gif_library.recognizes(address)):
                prepared = self.gif_library.prepare(address, width)
                if prepared is not None:
                    self.pending = ('rom_gif', prepared)
                    uc.emu_stop()
                    return
            if address in ROM_LIBRARY_IMPORTS:
                prepared = self.rom_library.prepare(address, width)
                if prepared is not None:
                    self.pending = ('rom_hle', prepared)
                    uc.emu_stop()
                    return
            if address in NOR_BYTE_TAIL_CASES:
                prepared = self.nor_byte_tail.prepare(address, width)
                if prepared is not None:
                    self.pending = ('nor_byte_tail', prepared)
                    uc.emu_stop()
                    return
        self.instruction_entries += 1
        self.last_instruction = (address, width)
        # ARMv4T two-byte instructions are Thumb; four-byte Thumb BL and
        # unknown hook widths still require the live CPSR for this label.
        self.recent_instructions.append(dict(address=address, width=width,
                                             state='Thumb' if width == 2 or self.cpu.cpsr & 32 else 'ARM'))
        if address == 0:
            self.mark('RESET_VECTOR', evidence='native reset instruction', virtual_policy=POLICY)
        elif address == 0x03C005AC:
            self.mark('RESET_HANDLER', **self.context())
        elif address == 0x03C00868:
            self._validate_relocation()
            self.mark('RUNTIME_RELOCATION', **self.context())
        elif address == 0x03B7FC50:
            self.mark('KERNEL_ENTRY', **self.context())

    def _observe_startup_admission(self, width):
        """Observe original accepted-source publication before its native POP.

        The contact path retains its original store witness and host contact
        release. A virtual boot cable uses original source-1000 acceptance,
        optionally with the RTC alarm source, the original branch predecessor
        and the actual caller's saved frame.
        Neither path creates an accepted flag or advances guest execution.
        """
        accepted = int.from_bytes(self.read(0x031680BE, 2), 'little')
        if accepted & 1:
            expected = self.firmware.data[0xB48F40:0xB48F60]
            if (self.cpu.cpsr & 0x3F != 0x33 or width != 2
                    or self.last_instruction != (0x03B48F5A, 2)
                    or self.read(0x03B48F40, len(expected)) != expected):
                raise Trap('OT756 native startup-admission boundary guard failed')
            if self.startup_contact_phase == 'held':
                self.board.keypad.set_contact(4, 2, False)
                self.startup_contact_phase = 'released-native-admission'
                self.trace('key', 'startup_contact_released', logical_key=0x17,
                           sense=4, drive=2, evidence='original STRH published accepted mask 1')
            evidence = 'native contact checks and accepted-mask store'
        elif (accepted in (8, 0x18)
                and getattr(self.profile, 'virtual_boot_accessory', None)
                in ('diagnostic-uart0', 'diagnostic-uart1')):
            expected = self.firmware.data[0xB48EB4:0xB48F68]
            source = 0x1008 if accepted == 0x18 else 0x1000
            sp = self.cpu.reg(13)
            if (self.cpu.cpsr & 0x3F != 0x33 or width != 2
                    or self.last_instruction != (0x03B48F42, 2)
                    or self.cpu.reg(4) != source or self.cpu.reg(5) != 0x031680BC
                    or accepted == 0x18 and getattr(self.profile, 'startup_latch', None) != 8
                    or self.cpu.reg(14) != 0x03B48EBB or sp & 3
                    or not any(region.base <= sp and sp + 24 <= region.base + region.size
                               and 'r' in region.permissions and 'w' in region.permissions
                               for region in self.memory.descriptors)
                    or self.read(sp + 20, 4) != (0x03B489ED).to_bytes(4, 'little')
                    or self.read(0x03167FE8, 2) != source.to_bytes(2, 'little')
                    or self.read(0x03B48EB4, len(expected)) != expected):
                raise Trap('OT756 native boot-accessory startup-admission boundary guard failed')
            evidence = f'native source-{source:04X} accepted-mask-{accepted:X} store and branch'
        else:
            return False
        self.mark('STARTUP_ADMISSION', evidence=evidence, **self.context())
        return True

    def _validate_remap(self):
        expected = self.firmware.data[0xB6AE14:0xB6AE60]
        if (self.cpu.cpsr & 0x3F != 0x13 or self.cpu.reg(0) != 0x03B6ADC0
                or self.cpu.reg(1) != 0x13D or self.cpu.reg(3) != 0x03C00020
                or self.read(0x03B6AE14, len(expected)) != expected
                or self.read(0, 0x4F4) != self.firmware.data[VECTOR_OFFSET:VECTOR_OFFSET+0x4F4]
                or any(self.cpu.reg(reg) != int.from_bytes(
                    self.firmware.data[VECTOR_OFFSET + 4*(reg-4):VECTOR_OFFSET + 4*(reg-3)], 'little')
                       for reg in range(4, 12))):
            raise Trap('OT756 virtual remap original-code/register/backing guard failed')

    def remap(self):
        self.memory.unmap(0)
        self.memory.map_shared(MemoryRegion(0, 0x1000, 'OT756 remapped low RAM', 'rwx', 0))
        self.remapped = True
        if self._last_cpu_before is not None and self.cpu.snapshot() != self._last_cpu_before:
            raise Trap('OT756 virtual remap changed guest registers')
        self._last_cpu_before = None
        self.trace('bootstrap', 'virtual_remap_replay', pc=self.cpu.reg(15), policy=POLICY,
                   replay_original_instruction=True)

    def _validate_relocation(self):
        for destination, source, size in COPY_RANGES:
            if self.read(destination, size) != self.firmware.data[source:source+size]:
                raise Trap(f'OT756 native scatter mismatch at {destination:#x}')
        for start, end in CLEAR_RANGES:
            if any(self.read(start, end-start)):
                raise Trap(f'OT756 native clear mismatch at {start:#x}')
        self.trace('bootstrap', 'native_scatter_verified', copies=[dict(
            destination=destination, raw_source=source, size=size) for destination, source, size in COPY_RANGES])

    @property
    def host_audio(self):
        from .sound import host_output
        return host_output(self)

    @property
    def sim_card(self):
        return self.board.card_channel_transport.card

    def reset(self, *, profile=None, sim_inserted=None):
        """Start native reset, optionally with an explicit new virtual policy.

        Policy changes apply only to the new CPU/devices. They cannot promote
        a restored late boot into an initialization path it never executed.
        """
        if sim_inserted is not None and type(sim_inserted) is not bool:
            raise ValueError('OT756 reset SIM presence requires an exact boolean')
        durable = self.board.card_channel_transport.durable_state()
        if sim_inserted is not None: durable['inserted'] = sim_inserted
        next_profile = self.profile if profile is None else profile
        from .sound import host_settings,close_host
        replacement = OT756Machine(self.firmware.path, next_profile, trace=self.trace,
            output=self.output, nvram=self.flash.path, read_only=self.flash.read_only, fresh=True,
            stop_at=self.stop_at,sim_inserted=durable['inserted'],audio_config=host_settings(self))
        # The live committed array is authoritative after a save-state rewind
        # or an explicitly fresh session. Disk can hold a different generation.
        # Retain only completed sectors; a reset cancels pending work and locks
        # all sectors again. Restore validates the copy without persisting it.
        try:
            replacement.board.card_channel_transport.adopt_durable(durable)
            reset_flash = replacement.flash.snapshot()
            reset_flash['sectors'] = dict(self.flash.sectors)
            replacement.flash.restore(reset_flash)
            replacement.flash_execute.refresh_committed()
            close_host(self)
            return replacement
        except BaseException:
            from .state import dispose
            dispose(replacement)
            raise

    def run(self, max_quanta=1, *, quantum=None, device_ticks=None):
        """Run native work with an explicit virtual time allowance per epoch.

        ``device_ticks`` is an invocation-only diagnostic override. It advances
        all existing devices together; it neither changes the saved profile nor
        skips native timer/IRQ delivery. It is not a physical clock rate.
        """
        quantum = self.profile.quantum if quantum is None else quantum
        device_ticks = (self.profile.counter_ticks_per_opportunity
                        if device_ticks is None else device_ticks)
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('OT756 diagnostic run requires positive work budgets')
        if type(device_ticks) is not int or not 1 <= device_ticks <= 0xFFFF:
            raise ValueError('OT756 device_ticks requires 1..65535 virtual raw ticks')
        if getattr(self, '_frame_poll_run', None) is not None:
            raise Trap('OT756 CPU run already has an active frame poll budget')
        if self.halted is not None:
            raise Trap(self.halted)
        if self.milestones.get('POWER_OFF') and self.board.power.phase == 'off':
            from .sound import stop_host
            stop_host(self)
            return 'POWER_OFF'
        self.board.sound.service_host()  # Resume presentation only on normal execution, never state load.
        from .boot_progress import reporter
        progress = reporter(self)
        if self.profile.virtual_epoch_policy == 'instruction-budget':
            try:
                return self._run_instruction_epochs(max_quanta, quantum, device_ticks, progress)
            finally:
                self._frame_poll_run = None
        for _ in range(max_quanta):
            self.pending = None
            self.requested_instructions += quantum
            self._frame_poll_run = (quantum,self.instruction_entries)
            try:
                self.cpu.run(quantum)
            except (UcError, Trap) as error:
                self.halted = f'OT756 CPU stop: {error}; pending={self.pending}; {self.context()}'
                raise Trap(self.halted) from error
            finally:
                self._frame_poll_run = None
            if self.pending and self.pending[0] == 'nor_execute_retry':
                self.flash_execute.resume_retry()
                continue
            self._advance_epoch(device_ticks, progress)
            if self.pending:
                result = self._finish_run_pending()
                if result is not None:
                    return result
        return 'budget_exhausted'

    def _advance_epoch(self, device_ticks, progress):
        """One positive device epoch, with the existing device ordering."""
        self.quanta += 1
        self.board.timers.advance(device_ticks)
        self.board.free_counter_alarm.observe_epoch()
        self.board.frame_clock.observe_epoch()
        self.board.source1_sample.observe_epoch()
        self.board.deadline_timer.observe_epoch()
        self.board.queued_timer.observe_epoch()
        self.board.dsp_mailbox.observe_epoch()
        if self.profile.virtual_external_port:
            self.board.external_link.observe_epoch()
        self.board.sound.observe_epoch()
        self.board.source0_timer.observe_epoch()
        self.board.source0_sample.observe_epoch()
        self.flash.advance(device_ticks)
        self.board.serial.advance(device_ticks)
        self.board.uart.advance(self.board.timers.elapsed_ticks,self.board.timers.epochs)
        self.board.power.advance(device_ticks)
        self.board.startup_sample.advance(device_ticks)
        self.board.card_channel_transport.advance(
            self.board.timers.elapsed_ticks,self.board.timers.epochs)
        if self._wap_udp is not None:
            self._wap_udp.advance()
        if progress is not None: progress.after_epoch()

    def _finish_run_pending(self):
        kind, value = self.pending
        self.pending = None
        if kind == 'rom_hle':
            self.rom_library.apply(value)
        elif kind == 'rom_gif':
            self.gif_library.apply(value)
        elif kind == 'rom_jpeg':
            self.jpeg_library.apply(value)
        elif kind == 'image_widget_layout':
            image_widget.apply(self, value)
        elif kind == 'debug_channel':
            debug_channel.apply(self, value)
        elif kind == 'nor_byte_tail':
            self.nor_byte_tail.apply(value)
        elif kind == 'nor_property':
            self.nor_property.finish(value)
        elif kind == 'remap':
            self.remap()
        elif kind == 'irq':
            if not self.cpu.take_exception('irq'):
                raise Trap('OT756 IRQ eligibility changed before exception entry')
            self.irq_entries += 1
            self.trace('irq', 'native_vector_entry', sources=self.board.interrupts.pending_irq,
                       **self.context())
        elif kind == 'stop':
            if value == 'POWER_OFF':
                from .sound import stop_host
                stop_host(self)
            return value
        else:
            self.halted = value
            raise Trap(value)
        return None

    def _run_instruction_epochs(self, max_quanta, quantum, device_ticks, progress):
        """Do not charge a whole clock epoch for an internal CPU hook yield.

        The budget counts successful model instruction admissions, plus scoped
        software-completed BX instructions which bypass the model callback.
        It is a deterministic work allowance, not physical instruction cycles.
        NOR mapping retries retain their no-epoch behavior. A real busy-poll
        yield or diagnostic stop still closes an epoch, so devices can complete.
        """
        for _ in range(max_quanta):
            used = 0
            zero_work_yields = 0
            while used < quantum:
                self.pending = None
                remaining = quantum-used
                before = self.instruction_entries
                before_bx = self.cpu.thumb_bx_pc_branches
                self.requested_instructions += remaining
                self._frame_poll_run = (remaining, before)
                try:
                    self.cpu.run(remaining)
                except (UcError, Trap) as error:
                    self.halted = f'OT756 CPU stop: {error}; pending={self.pending}; {self.context()}'
                    raise Trap(self.halted) from error
                work = self.instruction_entries-before+self.cpu.thumb_bx_pc_branches-before_bx
                if not 0 <= work <= remaining:
                    raise Trap('OT756 instruction epoch work allowance changed')
                used += work
                zero_work_yields = 0 if work else zero_work_yields+1
                if zero_work_yields > MAX_ZERO_WORK_YIELDS:
                    self.halted = (f'OT756 CPU stop: instruction epoch made no native progress across '
                        f'{MAX_ZERO_WORK_YIELDS} internal yields; pending='
                        f'{None if self.pending is None else self.pending[0]}; {self.context()}')
                    raise Trap(self.halted)
                if self.pending and self.pending[0] == 'nor_execute_retry':
                    self.flash_execute.resume_retry()
                    continue
                if self.pending is None:
                    # Software exception/alignment completion is an internal
                    # CPU boundary. Ordinary poll/observer yields need time.
                    if (used < quantum and self.cpu.last_stop_reason in
                            ('exception_entry', 'arm7_unaligned_ldr', 'scoped_unaligned_ldrh',
                             'scoped_thumb_bx_pc')):
                        continue
                    break
                if self.pending[0] == 'stop':
                    break
                result = self._finish_run_pending()
                if result is not None:
                    raise Trap('OT756 internal epoch yielded a terminal result')
            self._advance_epoch(device_ticks, progress)
            if self.pending:
                result = self._finish_run_pending()
                if result is not None:
                    return result
        return 'budget_exhausted'

    def summary(self):
        return dict(machine=self.model_id, firmware_sha256=self.firmware.sha256,
                    firmware_size=len(self.firmware.file_data), profile=self.profile.snapshot(),
                    policy=POLICY, milestones=self.milestones, quanta=self.quanta,
                    requested_instructions=self.requested_instructions,
                    instruction_entries=self.instruction_entries,
                    completed_instructions=None, board_time=dict(
                        domain='virtual raw counter ticks; not physical seconds',
                        elapsed_ticks=self.board.timers.elapsed_ticks, epochs=self.board.timers.epochs),
                    work_limitation='pre-instruction entries are not completed work or physical cycles',
                    cpu=self.cpu.snapshot(), remapped=self.remapped, halted=self.halted,
                    recent_instructions=list(self.recent_instructions),
                    recent_blocks=list(self.recent_blocks),
                    recent_transactions=list(self.board.transactions),
                    interrupts=self.board.interrupts.snapshot(), irq_entries=self.irq_entries,
                    free_counter_alarm=self.board.free_counter_alarm.summary(),
                    frame_clock=self.board.frame_clock.summary(),
                    frame_snapshot=self.board.frame_snapshot.summary(),
                    log_timestamp=self.board.log_timestamp.summary(),
                    error_log_timestamp=self.board.error_log_timestamp.summary(),
                    property_word=self.board.property_word.summary(),
                    ui_leaf_type=ui_leaf_type.summary(),
                    image_widget_layout=image_widget.summary(),
                    deadline_timer=self.board.deadline_timer.summary(),
                    queued_timer=self.board.queued_timer.summary(),
                    source0_timer=self.board.source0_timer.summary(),
                    frame_power=self.board.frame_power.summary(),
                    rom_library=self.rom_library.summary(),
                    gif_library=self.gif_library.summary(),
                    jpeg_library=self.jpeg_library.summary(),
                    debug_channel=dict(policy=debug_channel.POLICY, stateless=True,
                        scope='original output leaf and native BL provenance; virtual immediate drain; no RX'),
                    card_channel_pulse=dict(policy=card_channel_pulse.POLICY, stateless=True,
                        scope='card100/200 power observations; ATR only after native C300 reset'),
                    nor_byte_tail=self.nor_byte_tail.summary(),
                    nor_property=self.nor_property.summary(),
                    serial_fifo=self.board.serial.summary(), uart=self.board.uart.summary(),
                    dsp_mailbox=self.board.dsp_mailbox.summary(),
                    keypad=self.board.keypad.summary(), startup_contact_phase=self.startup_contact_phase,
                    power=self.board.power.summary(),
                    aux_serial_config=self.board.aux_serial_config.summary(),
                    card_channel_config=self.board.card_channel_config.summary(),
                    card_channel_transport=self.board.card_channel_transport.summary(),
                    external_port=self.board.external_port.summary(),
                    channel_config=self.board.channel_config.summary(),
                    interrupt_setup=self.board.interrupt_setup.summary(),
                    window_config=self.board.window_config.summary(),
                    flash_execute=self.flash_execute.summary(),
                    e2_init=self.board.e2_init.summary(),startup_sample=self.board.startup_sample.summary(),
                    source1_sample=self.board.source1_sample.summary(),
                    source0_sample=self.board.source0_sample.summary(),
                    pwm=self.board.pwm.summary(), sound=self.board.sound.summary(), board_policy=BOARD_POLICY,
                    lcd=self.board.lcd.summary(),
                    storage=dict(path=str(self.flash.path), read_only=self.flash.read_only,
                                 writes_supported=True, native_settings_verified=False,
                                 completed_operations=self.flash.completed_operations,
                                 pending=self.flash.pending, delta_written=self.flash.path.exists()))


# Capture the original poll callback/dispatch classes after this class exists,
# before any caller can customize an instance or construct a machine.
from . import nor_poll_yield as _nor_poll_yield  # noqa: E402,F401
