"""Native transport of the existing DSP snapshot request/release latch.

Original STRH instructions mutate shared device fields at the architectural
write, before later observers. Only histories/events are journaled; all Python
callbacks publish them first. Device advance() still owns every completion.
"""
from .dsp import DspControl
from .dsp_read_cache import DspReadCache


class SnapshotLatch:
    BASE = 0x06000000
    STORES = {0x5446: (1, bytes.fromhex('1181')),
              0x5452: (0, bytes.fromhex('1381'))}

    def __init__(self, machine, cache):
        self.machine, self.cache = machine, cache
        self.native = None
        self.running = False
        self.observing = False
        self._barrier_installed = False
        self.native_writes_enabled = True
        self.fast_writes = 0
        self._ticks = self._delay = None
        self._trace = machine.dsp.trace
        self._routes = None
        self._lcd_callbacks = None
        # A custom event callback can change the device at the write itself.
        # Such callbacks retain immediate Python delivery. A passive tracer
        # explicitly promises only diagnostic recording, never guest effects.
        passive = (machine._input_trace is None or
                   type(self._trace).__dict__.get('deferred_events') is True)
        gate = machine.irq_gate_reads
        factory = getattr(machine.cpu.native_hooks, 'request_latch', None)
        self.supported = bool(passive and gate is not None and gate.supported and factory)
        if self.supported:
            self.native = factory(cache, request_offset=DspControl.FRAME_REQUEST-self.BASE,
                                  status_offset=DspControl.FRAME_STATUS-self.BASE)
            self.supported = self.native is not None
        if self.supported:
            self.rebind()
        # Read-only native values also need an observation boundary, including
        # when mutable writes/custom event delivery use the Python fallback.
        if gate is not None and gate.supported:
            machine.cpu.native_hooks.set_python_callback_barrier(self._before_callback,
                                                                  self._after_callback)
            self._barrier_installed = True

    @property
    def enabled(self):
        return self.supported and self.native_writes_enabled and self.machine.irq_gate_reads.enabled

    def finalize_routes(self):
        """Record the complete constructor-owned bus before any execution."""
        self._routes = tuple(self.machine.devices.routes)
        self._lcd_callbacks = self._lcd_signature()

    def _lcd_signature(self):
        lcd = self.machine.lcd_bus
        return (getattr(lcd.read, '__func__', None), getattr(lcd.write, '__func__', None),
                lcd.trace, lcd.context, lcd.selected_panel, lcd.display,
                getattr(getattr(lcd.display, 'observe_lcd_word', None), '__func__', None))

    def _board_callbacks_valid(self):
        # LCD mappings use canonical board callbacks rather than opaque host
        # observers. Replacing any callback returns them to the conservative
        # path before it runs, including replacements made mid-CPU interval.
        if self._lcd_callbacks is None:
            return False
        # Evaluate every signature accessor before comparing, as on the
        # original route. Fixed tuples avoid the generator and zip objects;
        # other iterable shapes from replaced helpers retain zip's behavior.
        current = self._lcd_signature()
        original = self._lcd_callbacks
        if (type(current) is tuple and type(original) is tuple
                and len(current) == 7 and len(original) == 7):
            return (current[0] is original[0] and current[1] is original[1]
                and current[2] is original[2] and current[3] is original[3]
                and current[4] is original[4] and current[5] is original[5]
                and current[6] is original[6])
        return all(value is expected for value, expected in zip(current, original))

    def rebind(self, *, restored=False):
        if self.native is None:
            return
        self.native.revoke()
        self.native._state.rule_count = 0
        self.machine.dsp.bind_frame_latch(self.native.values,
            revoke=self.native.revoke, restored=restored)
        self.running = False
        self._ticks = self._delay = None

    def before_cpu(self):
        self.observing = bool(self.machine.irq_gate_reads is not None
                              and self.machine.irq_gate_reads.running)
        self.running = self.enabled and not self.machine.irq_boundary.replaying
        self._publish()

    def _publish(self):
        if self.native is None:
            return
        machine, dsp = self.machine, self.machine.dsp
        if (not self.running or not self.enabled or machine.pending is not None
                or not dsp.offline or dsp.trace is not self._trace
                or dsp._frame_latch is not self.native.values
                or machine.devices.trace_mmio or machine.irq_boundary.replaying
                or tuple(machine.devices.routes) != self._routes
                or any(machine.devices._device(address, 2) is not dsp for address in
                       (dsp.FRAME_REQUEST, dsp.FRAME_STATUS))
                or type(dsp.ticks) is not int or type(dsp.snapshot_ticks) is not int
                or dsp.ticks < 0 or dsp.snapshot_ticks <= 0
                or dsp.ticks+dsp.snapshot_ticks >= 1 << 64):
            self.native.revoke()
            return
        self._ticks, self._delay = dsp.ticks, dsp.snapshot_ticks
        allow_wait = machine.poll_reads.prepare_request()
        self.native.publish(ticks=self._ticks, delay=self._delay, allow_wait=allow_wait)

    def _before_callback(self, kind):
        if kind == 'board' and not self._board_callbacks_valid():
            kind = 'observer'
        if (lcd := getattr(self.machine, 'lcd_writes', None)) is not None:
            lcd.before_callback(kind)
        if not self.observing:
            return
        if self.cache.counter.record_count:
            self.machine.irq_gate_reads.flush()
        if kind in ('observer', 'board'):
            poll = self.machine.poll_reads._native_wait
            if poll is not None and (kind == 'observer' or poll._state.pending):
                poll.require_fallback()
        if kind == 'observer':
            if self.native is not None:
                self.native.revoke()
            polling = self.machine.poll_reads
            if polling.cache.active or polling.cache._state.skipped:
                polling.flush()
            reads = self.machine.dsp_read_cache
            if reads.running:
                reads.rebind()
            if (mailbox := getattr(self.machine, 'mailbox_reads', None)) is not None:
                mailbox.rebind()
            writes = getattr(self.machine, 'repeat_writes', None)
            if writes is not None:
                writes.revoke()

    def _after_callback(self, kind):
        # Opaque observers may change any board field. Their future native
        # permission stays revoked. Known bus callbacks can publish a fresh
        # predicate after their real, width-checked device operation finishes.
        if self.running and kind == 'mmio' and not self.native.active:
            self._publish()
        if (lcd := getattr(self.machine, 'lcd_writes', None)) is not None:
            lcd.after_callback()

    def observe_write(self, address, width, value):
        if (not self.running or not self.enabled or width != 2
                or address != DspControl.FRAME_REQUEST or value not in (0, 1)):
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        rule = self.STORES.get(pc)
        if rule is None or value != rule[0] or not cpsr & 32:
            return
        code = rule[1]
        if (self.machine.read(pc, 2) != code or
                self.machine.firmware.data[pc+0x507188:pc+0x50718A] != code):
            return
        opcode = int.from_bytes(code, 'little')
        rn, rd, addend = (opcode >> 3) & 7, opcode & 7, ((opcode >> 6) & 31)*2
        if cpu.reg(rn)+addend != address or cpu.reg(rd) != value:
            return
        self.native.learn_store(value=value, pc=pc, cpsr=cpsr, code=code,
            address_register=DspReadCache.REGISTERS[rn], address_addend=addend,
            source_register=DspReadCache.REGISTERS[rd])

    def record(self, address, pc, cpsr, value, kind, *, ticks, elapsed):
        rule = self.STORES.get(pc)
        if (self.native is None or rule is None or value != rule[0] or not cpsr & 32
                or address != DspControl.FRAME_REQUEST or self._ticks is None
                or kind not in ('latch_request', 'latch_release', 'latch_abort')
                or (kind == 'latch_request') != (value == 1)):
            raise RuntimeError('OT715 native snapshot store lost its original latch proof')
        due = self._ticks+self._delay if value else None
        if value:
            self.machine.poll_reads.record_request(ticks=self._ticks, due=due)
        # Native writes already revoked the ready-value authorization. Update
        # its Python publication mirror without applying the store a second time.
        self.machine.dsp_read_cache.after_write(address, 2, value)
        context = dict(pc=pc, state='Thumb', mode=cpsr & 31, emulated_time=ticks,
                       time_unit='board phase ticks' if elapsed else 'deterministic device ticks')
        self.machine.dsp.record_frame_latch_write(value, context=context,
            ticks=self._ticks, due=due, aborted=kind == 'latch_abort')
        self.fast_writes += 1
        return True

    def finish_cpu(self):
        if self.observing:
            self.machine.irq_gate_reads.flush()
        self.observing = self.running = False
        if self.native is not None:
            self.native.end()

    def close(self):
        self.finish_cpu()
        if self._barrier_installed:
            self.machine.cpu.native_hooks.set_python_callback_barrier(None)
            self._barrier_installed = False
        if self.native is not None:
            self.machine.dsp.bind_frame_latch(None)
            self.native.close()
        self.supported = False
