"""Transport proved write-only LCD transfers without per-byte Python entry.

The original STRB and mapped store still execute. Only host LCD observation is
journaled; it is published before every Python callback and CPU return. Control
stores use a separate ordered journal; unproved bytes, read attempts and invalid
geometry keep the normal bus.
"""
import ctypes
from collections import deque
from hashlib import sha256

from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace
from .display import (LCDWriteBus, OT715Display, LCD_COMMAND_PORT, LCD_DATA_PORT,
                      LCD_PANEL_DESCRIPTOR)
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from .lcd_observer import get_observer


_BUS_METHODS = (LCDWriteBus.write, LCDWriteBus._write, LCDWriteBus._observe_transfer)
_PIXELS = OT715Display.observe_lcd_word
_HANDLES = LCDWriteBus.handles
_HASH = type(sha256())


class LCDWrites:
    GUARD = 0x030005B0
    STORES = (0x03CF1272, 0x03CF127A)

    def __init__(self, machine, mappings, peer):
        from .machine import OT715Machine
        self.machine, self.peer = machine, peer
        self.bus = machine.lcd_bus
        self.journal = next((getattr(mapping, 'journal', None) for mapping in mappings
                             if getattr(mapping, 'base', None) == LCD_DATA_PORT), None)
        command = next((getattr(mapping, 'journal', None) for mapping in mappings
                        if getattr(mapping, 'base', None) == LCD_COMMAND_PORT), None)
        self.commands = (command if self.journal is not None and command is not None
                         and self.journal.order_with(command) else None)
        self._context = OT715Machine.context
        self._trace, self._panel = self.bus.trace, self.bus.selected_panel
        self._routes = tuple(machine.devices.routes)
        passive = (machine._input_trace is None or
                   type(self._trace).__dict__.get('deferred_events') is True)
        self.supported = bool(self.journal is not None and passive
            and len(machine.firmware.data) == EXPECTED_SIZE
            and machine.firmware.sha256 == EXPECTED_SHA256
            and machine.irq_gate_reads is not None and machine.irq_gate_reads.supported)
        self.running = self._flushing = False
        self.fast_writes = 0
        self.bulk_writes = 0
        self.command_writes = 0
        self._observer = get_observer()
        self._bulk = False
        self._guard = self._guard_owner = None
        self._guard_address = None
        self._elapsed = False
        self._resume_ram_writes = False
        from .gui_writes import GUIWrites
        self.gui = GUIWrites(machine)

    @property
    def enabled(self):
        return self.supported and self.machine.irq_gate_reads.enabled

    def _guard_source(self):
        # This is the exact allocation used by mem_map_ptr, not a copy of the
        # descriptor. Retain its owner even if the host later replaces a map.
        for region, allocation, pointer, offset, source in self.machine.memory._shared.values():
            if region.base <= self.GUARD and self.GUARD+4 <= region.base+region.size:
                address = pointer+self.GUARD-region.base
                if self._guard_owner is allocation and self._guard_address == address:
                    return self._guard
                self._guard_owner = allocation
                self._guard_address = address
                self._guard = ctypes.c_uint32.from_address(address)
                return self._guard
        return None

    def _valid(self, *, commands=False):
        machine, bus = self.machine, self.bus
        # Most intervals have no eligible GRAM payload. Reject those cheaply;
        # every successful authorization still checks all ownership, callback
        # and backing-store proofs below.
        if type(bus) is not LCDWriteBus or type(bus._partial) is not dict:
            return False
        if commands:
            if ('data' in bus._partial or ('command' in bus._partial
                    and (type(bus._partial['command']) is not int
                         or not 0 <= bus._partial['command'] <= 255))):
                return False
        elif (type(bus.cursor) is not int
                or not 0 <= bus.cursor >> 5 < 100 or not 0 <= bus.cursor & 31 <= 18
                or type(bus.command) is not int or bus.command != 0x12
                or 'command' in bus._partial
                or ('data' in bus._partial and (type(bus._partial['data']) is not int
                                               or not 0 <= bus._partial['data'] <= 255))):
            return False
        return (self.enabled and machine.pending is None
            and not machine.irq_boundary.replaying
            and 'MILESTONE_FIRST_FRAMEBUFFER_WRITE' in machine.milestones
            and type(bus) is LCDWriteBus and machine.lcd_bus is bus
            and bus.display is machine.display and type(bus.display) is OT715Display
            and bus.display._core is machine and bus.display.source == 'lcd_gram'
            and type(bus.display.lcd_raw) is bytearray and len(bus.display.lcd_raw) == 3750
            and type(bus.display.lcd_written_pixels) is set and type(bus.display.dirty_rows) is set
            and getattr(machine.mark, '__func__', None) is CoreMachine.mark
            and bus.trace is self._trace and machine.trace is self._trace
            and bus.selected_panel is self._panel
            and getattr(machine.context, '__func__', None) is self._context
            and getattr(bus.context, '__func__', None) is self._context
            and getattr(bus.context, '__self__', None) is machine
            and getattr(machine.read, '__func__', None) is CoreMachine.read
            and getattr(machine.u32, '__func__', None) is CoreMachine.u32
            and getattr(machine.memory.read, '__func__', None) is AddressSpace.read
            and all(getattr(getattr(bus, name), '__func__', None) is method
                    for name, method in zip(('write','_write','_observe_transfer'), _BUS_METHODS))
            and bus.handles is _HANDLES
            and type(bus.widths) is dict and type(bus.recent) is deque
            and type(bus._stream_digest) is _HASH
            and all(type(value) is int for value in (bus.writes,bus.command_writes,
                bus.data_writes,bus.command_bytes,bus.data_bytes,bus.widths.get(1),
                bus.gram_writes,bus.display.lcd_writes))
            and getattr(bus.display.observe_lcd_word, '__func__', None) is _PIXELS
            and tuple(machine.devices.routes) == self._routes
            and bus._panel == LCD_PANEL_DESCRIPTOR
            and type(bus.registers) is dict and type(bus.gram) is dict
            and (commands or (type(bus.command) is int and bus.command == 0x12
                and type(bus.registers.get(5)) is int and bus.registers[5] == 4
                and type(bus.registers.get(0x10)) is int
                and type(bus.cursor) is int and 0 <= bus.cursor >> 5 < 100
                and 0 <= bus.cursor & 31 <= 18)))

    def _publish_commands(self):
        if self.commands is None:
            return
        self.commands.revoke()
        bus = self.bus
        # Idle completed rows reject cheaply. An ordinary high command byte
        # can establish a fresh authorization for its remaining low byte.
        if (not self.running or type(bus._partial) is not dict or 'data' in bus._partial
                or ('command' not in bus._partial and type(bus.cursor) is int and bus.cursor < 0)
                or not self._valid(commands=True)):
            return
        guard = self._guard_source()
        if guard is not None and guard.value == LCD_PANEL_DESCRIPTOR:
            self.commands.prepare(address=LCD_COMMAND_PORT,
                byte_budget=1 if 'command' in bus._partial else 2,
                time=self.machine.time, guard=guard,
                guard_value=LCD_PANEL_DESCRIPTOR, peer=self.peer)

    def _publish(self):
        self.journal.revoke()
        self._bulk = False
        if not self.running or not self._valid():
            return
        guard = self._guard_source()
        if guard is None or guard.value != LCD_PANEL_DESCRIPTOR:
            return
        amount = 2*((self.bus.cursor >> 5)+1)-int('data' in self.bus._partial)
        # Each later completed word reads this old GRAM value before applying
        # the original mask. Noncanonical host-injected values keep the
        # ordinary writer and its original synchronous exception boundary.
        old_words = tuple(self.bus.gram.get(cursor,0)
                          for cursor in range(self.bus.cursor, -1, -32))
        if any(type(value) is not int for value in old_words):
            return
        # The optional compiled controller observer uses bounded C integers.
        # Host-injected values outside that domain retain Python's unbounded
        # arithmetic; the original hardware payload and timing do not change.
        bus, display = self.bus, self.bus.display
        self._bulk = bool(self._observer is not None
            and 0 <= bus.registers[0x10] <= 0xFFFF
            and all(0 <= value <= 0xFFFF for value in old_words)
            and type(display.dirty) is bool
            and type(self.machine.milestones) is dict
            and all(0 <= value < (1 << 64)-256 for value in
                (bus.writes, bus.data_writes, bus.data_bytes, bus.widths[1],
                 bus.gram_writes, display.lcd_writes)))
        self._elapsed = self.machine.host_clock is not None
        self.journal.prepare(address=LCD_DATA_PORT, byte_budget=amount,
            time=self.machine.time, guard=guard, guard_value=LCD_PANEL_DESCRIPTOR, peer=self.peer)

    def before_cpu(self):
        self.running = bool(self.enabled and self.machine.irq_gate_reads.running)
        self._elapsed = self.machine.host_clock is not None
        if self.journal is not None:
            self._publish()
        self._publish_commands()
        self.gui.before_cpu()
        if self.running:
            self.machine.display.arm_ram_writes(self._context)

    def after_write(self, device, address, width, value):
        if not self.running or device is not self.bus:
            return
        # Learn only after an original successful byte store, independently of
        # whether the newly current controller state is eligible for batching.
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        journal = (self.journal if address == LCD_DATA_PORT else
                   self.commands if address == LCD_COMMAND_PORT else None)
        if journal is not None and width == 1 and pc in self.STORES and cpsr & 0x3f == 0x33:
            code = self.machine.firmware.data[pc-0x03A00000:pc-0x03A00000+2]
            if code == self.machine.read(pc,2):
                from unicorn.arm_const import UC_ARM_REG_R3, UC_ARM_REG_R4
                journal.learn_store(pc=pc,cpsr=cpsr,code=code,
                    address_register=UC_ARM_REG_R3,address_addend=0,source_register=UC_ARM_REG_R4)
        self._publish()
        self._publish_commands()

    def flush(self):
        if self.commands is not None and self.commands.pending:
            if self.journal.pending:
                raise RuntimeError('Ordered LCD journals contain overlapping histories')
            rows = self.commands.drain()
            self._flushing = True
            completed = False
            try:
                for address, pc, cpsr, value, width, ticks in rows:
                    context = dict(pc=pc,state='Thumb' if cpsr & 32 else 'ARM',mode=cpsr & 31,
                        emulated_time=ticks,time_unit=('board phase ticks' if self._elapsed
                                                     else 'deterministic device ticks'))
                    self.bus._write(address,width,value,context=context,panel=LCD_PANEL_DESCRIPTOR)
                    self.command_writes += 1
                completed = True
            finally:
                self._flushing = False
                if completed:
                    self.commands.resume_peer()
        if self.journal is None or self._flushing or not self.journal.pending:
            return
        rows = self.journal.drain()
        self._flushing = True
        completed = False
        try:
            if self._bulk:
                count = self._observer.replay(self.bus, rows,
                    'board phase ticks' if self._elapsed else 'deterministic device ticks')
                if count != len(rows):
                    raise RuntimeError('Native LCD observer lost an accepted port store')
                self.fast_writes += count
                self.bulk_writes += count
                completed = True
                return
            for address, pc, cpsr, value, width, ticks in rows:
                context = dict(pc=pc,state='Thumb' if cpsr & 32 else 'ARM',mode=cpsr & 31,
                    emulated_time=ticks,time_unit=('board phase ticks' if self._elapsed
                                                 else 'deterministic device ticks'))
                self.bus._write(address,width,value,context=context,panel=LCD_PANEL_DESCRIPTOR)
                self.fast_writes += 1
            completed = True
        finally:
            self._flushing = False
            if completed:
                self.journal.resume_peer()

    def before_callback(self, kind):
        self._resume_ram_writes = self.machine.display.flush_ram_writes()
        self.gui.before_callback()
        self.flush()
        # Even a trusted board callback may change LCD observation policy.
        # Its next ordinary LCD write must prove a fresh payload budget.
        if self.journal is not None:
            self.journal.revoke()
        if self.commands is not None:
            self.commands.revoke()
        if kind == 'observer':
            self.running = False

    def after_callback(self):
        # The RAM count has its own fixed-span proof. Revalidate it after an
        # observer even when LCD/MMIO permissions must stay revoked.
        if self._resume_ram_writes:
            self._resume_ram_writes = False
            if self.enabled:
                self.machine.display.arm_ram_writes(self._context)

    def finish_cpu(self):
        self._resume_ram_writes = False
        self.machine.display.flush_ram_writes()
        self.gui.finish_cpu()
        self.flush()
        self.running = False
        if self.journal is not None:
            self.journal.revoke()
        if self.commands is not None:
            self.commands.revoke()

    def rebind(self):
        self.finish_cpu()

    def close(self):
        self.finish_cpu()
        self.machine.display._drop_ram_hook()
        self.gui.close()
        if self.journal is not None:
            self.journal.close()
        if self.commands is not None:
            self.commands.close()
        self.supported = False
