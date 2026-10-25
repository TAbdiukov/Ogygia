"""Transport the four original ARM interrupt-mask halfword stores.

Each guest STRH still executes. The shared register and IRQ/FIQ eligibility
change at that architectural store; only their passive histories are deferred
until the next Python callback. Pending sources and source routing remain
owned by the ordinary interrupt controller and its real peripheral updates.
"""
import ctypes
from collections import deque

from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from .interrupts import InterruptController
from .dsp_read_cache import DspReadCache
from .devices import Devices
from .irq_gate_reads import IRQGateReads
from .repeated_writes import RepeatedWrites
from .poll_cache import PollReadCache
from .mailbox_reads import MailboxReads
from .snapshot_latch import SnapshotLatch
from .lcd_writes import LCDWrites


_METHOD_NAMES = ('read', 'write', '_event', 'sync_gate_counter',
                 'bind_mask_source', 'sync_mask_source')
_METHODS = tuple(getattr(InterruptController, name) for name in _METHOD_NAMES)
_PROPERTIES = tuple(getattr(InterruptController, name) for name in
                    ('mask', 'irq_pending', 'fiq_pending', 'fiq_routes'))


class IRQMaskWrites:
    BASE = 0x06000000
    # Exact original vector-page STRH instructions, including STRHNE.
    STORES = {
        0x1EC: (0x06002898, bytes.fromhex('b839c7e1'), 7, 0x98, 3, 'set', 0),
        0x1F4: (0x0600289C, bytes.fromhex('bc39c711'), 7, 0x9C, 3, 'set', 16),
        0x238: (0x06002890, bytes.fromhex('b009c7e1'), 7, 0x90, 0, 'clear', 0),
        0x240: (0x06002894, bytes.fromhex('b409c711'), 7, 0x94, 0, 'clear', 16),
    }

    def __init__(self, machine, cache):
        from .machine import OT715Machine
        self.machine, self.cache = machine, cache
        self.irq = machine.irq
        self._trace, self._context = self.irq.trace, OT715Machine.context
        self._routes = tuple(machine.devices.routes)
        self._owners = tuple((name, getattr(machine, name)) for name in
            ('devices', 'irq_gate_reads', 'repeat_writes', 'poll_reads', 'dsp_read_cache',
             'mailbox_reads', 'snapshot_latch', 'lcd_writes'))
        self._callbacks = ((machine, 'device_write', OT715Machine.device_write),
            (machine, 'device_read', OT715Machine.device_read),
            (machine, 'bus_write', CoreMachine.bus_write),
            (machine, 'mapped_write', CoreMachine.mapped_write),
            (machine.devices, 'write', Devices.write),
            (machine.devices, '_device', Devices._device),
            (machine.devices, '_record', Devices._record),
            (machine.irq_gate_reads, 'before_write', IRQGateReads.before_write),
            (machine.poll_reads, 'after_write', PollReadCache.after_write),
            (machine.dsp_read_cache, 'after_write', DspReadCache.after_write),
            (machine.mailbox_reads, 'after_write', MailboxReads.after_write),
            (machine.snapshot_latch, 'observe_write', SnapshotLatch.observe_write),
            (machine.lcd_writes, 'after_write', LCDWrites.after_write))
        if machine.repeat_writes is not None:
            self._callbacks += ((machine.repeat_writes, 'before_write', RepeatedWrites.before_write),
                                (machine.repeat_writes, 'observe', RepeatedWrites.observe))
        self.native = None
        self.running = False
        self._change_callback = self.before_mutation
        self.fast_writes = 0
        self.mask = ctypes.c_uint32()
        self.pending = ctypes.c_uint32()
        self.routes = ctypes.c_uint32()
        self.shadows = {rule[0]: ctypes.c_uint32() for rule in self.STORES.values()}
        passive = (machine._input_trace is None or
                   type(self._trace).__dict__.get('deferred_events') is True)
        gate = machine.irq_gate_reads
        factory = getattr(machine.cpu.native_hooks, 'bit_mask_stores', None)
        self.supported = bool(factory and passive and gate is not None
            and gate.supported and gate.status_source is not None
            and len(machine.firmware.data) == EXPECTED_SIZE
            and machine.firmware.sha256 == EXPECTED_SHA256)
        if self.supported:
            self.native = factory(cache)
            self.supported = self.native is not None
        self.rebind()

    @property
    def enabled(self):
        return self.supported and self.machine.irq_gate_reads.enabled

    def _valid(self):
        machine, irq = self.machine, self.irq
        gate = machine.irq_gate_reads
        return (self.enabled and type(irq) is InterruptController
            and machine.irq is irq and machine.pending is None
            and irq.BASE == 0x06002800 and irq.SOURCE_COUNT == 28
            and irq.SOURCE_MASK == 0x0FFFFFFF
            and not machine.irq_boundary.replaying and not machine.devices.trace_mmio
            and irq.trace is self._trace and machine.trace is self._trace
            and type(machine.devices) is Devices and machine.devices.machine is machine
            and type(machine.devices._recent) is deque and type(machine.devices._polls) is dict
            and machine.devices._position_supported is True
            and all(getattr(machine, name) is owner for name, owner in self._owners)
            and all(getattr(getattr(owner, name), '__func__', None) is expected
                    for owner, name, expected in self._callbacks)
            and getattr(self.cache.before_slow, '__func__', None) is IRQGateReads.flush
            and getattr(self.cache.before_slow, '__self__', None) is gate
            and tuple(machine.devices.routes) == self._routes
            and all(machine.devices._device(address, 2) is irq for address in self.shadows)
            and all(getattr(getattr(irq, name), '__func__', None) is expected
                    for name, expected in zip(_METHOD_NAMES, _METHODS))
            and all(getattr(type(irq), name) is expected for name, expected in zip(
                    ('mask', 'irq_pending', 'fiq_pending', 'fiq_routes'), _PROPERTIES))
            and getattr(machine.context, '__func__', None) is self._context
            and getattr(machine.read, '__func__', None) is CoreMachine.read
            and getattr(machine.memory.read, '__func__', None) is AddressSpace.read
            and irq._gate_counter is self.cache.counter
            and irq._status_source is gate.status_source
            and irq._mask_before_change is self._change_callback
            and gate.status_running
            and type(irq.mask) is int and 0 <= irq.mask <= irq.SOURCE_MASK
            and type(irq.pending) is int and 0 <= irq.pending <= 0xFFFFFFFF
            and type(irq.config) is list and len(irq.config) == irq.SOURCE_COUNT
            and all(type(value) is int and 0 <= value <= 0x3F for value in irq.config)
            and type(irq.shadow) is dict
            and all(type(irq.shadow.get(address, 0)) is int
                    and 0 <= irq.shadow.get(address, 0) <= 0xFFFF for address in self.shadows))

    def _publish(self):
        if self.native is None:
            return
        self.native.revoke()
        if not self.running or not self._valid():
            return
        irq = self.irq
        if irq._mask_source is not self.mask:
            irq.bind_mask_source(self.mask, revoke=self.native.revoke,
                                 before_change=self._change_callback)
        self.pending.value = irq.pending
        self.routes.value = irq.fiq_routes
        for address, source in self.shadows.items():
            source.value = irq.shadow.get(address, 0)
        self.native.publish(mask=self.mask, pending=self.pending, routes=self.routes,
            status=self.machine.irq_gate_reads.status_source,
            input_mask=irq.SOURCE_MASK, primary_clear_bit=0x80, routed_clear_bit=0x40)

    def before_cpu(self):
        self.running = bool(self.enabled and self.machine.irq_gate_reads.running)
        self._publish()

    def before_callback(self, kind):
        if self.native is not None:
            self.native.revoke()
        if kind == 'observer':
            self.running = False

    def before_mutation(self):
        # Direct controller APIs, as well as mapped writes, publish all older
        # observations before changing pending/routing or the mask itself.
        if self.native is not None:
            self.native.revoke()
            if self.cache.counter.record_count:
                self.machine.irq_gate_reads.flush()

    def after_callback(self, kind):
        # Only the constructor-owned bus may renew permission. Arbitrary
        # observers remain revoked until the next completed CPU interval.
        if self.running and kind in ('mmio', 'board'):
            self._publish()

    def observe_write(self, address, width, value):
        if not self.running or not self.enabled or width != 2 or address not in self.shadows:
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        rule = self.STORES.get(pc)
        if (rule is None or cpsr & 32 or (cpsr & 31) not in (0x10,0x11,0x12,0x13,0x17,0x1B,0x1F)
                or address != rule[0] or type(value) is not int or not 0 <= value <= 0xFFFF
                or not self._valid()):
            return
        target, code, rn, addend, rd, operation, shift = rule
        external = self.machine.firmware.data[0x200000+pc:0x200004+pc]
        if (external != code or self.machine.read(pc, 4) != code
                or cpu.reg(rn)+addend != target or cpu.reg(rd) & 0xFFFF != value):
            return
        self.native.learn_store(offset=address-self.BASE, pc=pc, cpsr=cpsr, code=code,
            address_register=DspReadCache.REGISTERS[rn], address_addend=addend,
            source_register=DspReadCache.REGISTERS[rd],
            operation=(self.native.OR_SET if operation == 'set' else self.native.AND_CLEAR),
            shift=shift, allowed_mask=self.irq.SOURCE_MASK, shadow=self.shadows[address])

    def records(self, decodedrows=None):
        return () if self.native is None else self.native.records(decodedrows)

    def record(self, address, pc, cpsr, value, metadata):
        rule = self.STORES.get(pc)
        (offset, row_pc, row_cpsr, row_value, old_mask, mask,
         pending, routes, status, release) = metadata
        if (rule is None or address != rule[0] or cpsr & 32
                or (offset+self.BASE, row_pc, row_cpsr, row_value) != (address,pc,cpsr,value)):
            raise RuntimeError('OT715 native IRQ mask store lost its original instruction proof')
        bits = value << rule[6]
        expected = ((old_mask | bits) if rule[5] == 'set' else (old_mask & ~bits)) & self.irq.SOURCE_MASK
        active = pending & ~mask & self.irq.SOURCE_MASK
        if (mask != expected or status != active & ~routes
                or release != ((0x80 if status else 0) | (0x40 if active & routes else 0))):
            raise RuntimeError('OT715 native IRQ mask store lost its controller proof')
        # The native store already changed the physical register. Publish its
        # shadow and event using the values captured at that store, rather
        # than interpreting the event through a later mask/pending state.
        self.irq.shadow[address] = value
        if self._trace:
            self._trace('irq', 'mask_set' if rule[5] == 'set' else 'mask_clear',
                pending=pending, mask=mask, address=address, value=value)
        self.fast_writes += 1
        return True

    def finish_cpu(self):
        if self.native is not None:
            self.machine.irq_gate_reads.flush()
            self.native.end()
        self.irq.sync_mask_source()
        self.running = False

    def rebind(self, *, restored=False):
        self.running = False
        if self.native is None:
            return
        self.native.revoke()
        self.irq.bind_mask_source(None, restored=restored)
        value = self.irq.mask
        if type(value) is int and 0 <= value <= self.irq.SOURCE_MASK:
            self.irq.bind_mask_source(self.mask, revoke=self.native.revoke,
                                      before_change=self._change_callback)

    def close(self):
        self.finish_cpu()
        self.irq.bind_mask_source(None)
        if self.native is not None:
            self.native.close()
        self.supported = False
