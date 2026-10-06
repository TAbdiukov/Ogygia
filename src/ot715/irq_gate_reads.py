"""Optional OT-only host filter for the established counted IRQ gate.

Original aligned LDRH instructions still execute. The native scalar retains
the existing controller policy; outer releases, uncertain contexts, detailed
trace and diagnostic thresholds use the original Python/replay route.
"""
from unicorn import arm_const
from phoneemu.native_hooks import CounterMMIORead
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE


class IRQGateReads:
    BASE = 0x06000000
    OPERATIONS = {0x060028C8: CounterMMIORead.INCREMENT,
                  0x060028C0: CounterMMIORead.DECREMENT,
                  0x060028C4: CounterMMIORead.PEEK}

    def __init__(self, machine, cache, *, trace_irq=False, enabled=True):
        if type(enabled) is not bool:
            raise ValueError('OT715 native poll cache selection must be boolean')
        self.machine, self.cache = machine, cache
        self.supported = (isinstance(cache, CounterMMIORead) and cache.backend == 'native'
                        and len(machine.firmware.data) == EXPECTED_SIZE
                        and machine.firmware.sha256 == EXPECTED_SHA256
                        and not machine.devices.trace_mmio and not trace_irq)
        self.enabled = self.supported and enabled
        self.running = False
        self.fast_reads = 0
        self._time = 0
        self._elapsed = False
        if isinstance(cache, CounterMMIORead):
            cache.before_slow = self.flush
        if self.enabled:
            self.rebind()

    @property
    def pending_reads(self):
        return self.cache.pending_reads if self.enabled else 0

    def rebind(self, *, enabled=None):
        """Restore the saved integer into a newly constructed runtime scalar."""
        if enabled is not None:
            if type(enabled) is not bool:
                raise ValueError('OT715 native poll cache selection must be boolean')
            self.enabled = self.supported and enabled
        if not self.supported:
            return
        depth = self.machine.irq.__dict__['gate_depth']
        self.cache.counter.value = depth
        # Set the scalar before detaching even when a freshly constructed clone
        # still has a bound zero scalar but its restored integer is nonzero.
        self.machine.irq.bind_gate_counter(self.cache.counter if self.enabled else None)
        if self.enabled:
            state = self.cache.counter
            for poll in state.polls[:state.poll_count]:
                previous = self.machine.devices._polls.get((poll.pc, self.BASE + poll.offset, 2))
                if previous is None:
                    poll.valid = 0
                else:
                    poll.value, poll.repeat = previous
                    poll.valid = 1

    def set_enabled(self, enabled):
        """Change host filtering only at a completed slice/transaction boundary."""
        if type(enabled) is not bool:
            raise ValueError('OT715 native poll cache selection must be boolean')
        self.end_slice()
        selected = self.supported and enabled
        if selected == self.enabled:
            return
        if self.enabled:
            self.machine.irq.bind_gate_counter(None)
        self.enabled = selected
        self.rebind()

    def begin_slice(self):
        self.flush()
        if (writes := getattr(self.machine, 'repeat_writes', None)) is not None:
            writes.before_slice()
        self.running = self.enabled and not self.machine.irq_boundary.replaying
        if not self.enabled:
            return
        if not self.running:
            self.cache.end_counter()
            return
        self._time = self.machine.time
        self._elapsed = self.machine.host_clock is not None
        self.machine.irq.sync_gate_counter()
        self.cache.begin_counter()

    def end_slice(self):
        if isinstance(self.cache, CounterMMIORead):
            self.cache.end_counter()
        self.running = False
        self.flush()

    def flush(self):
        """Publish each original transaction before a slow access or observer.

        Drain to zero first: Devices' public observation getters also call this
        method. All rows in a CPU slice have the same board time, as on the
        ordinary callback path; they do not advance the clock.
        """
        if not self.enabled or not self.cache.pending_transactions:
            return
        rows = self.cache.drain_counter()
        if rows:
            devices = self.machine.devices
            for offset, pc, cpsr, value, repeat in rows:
                address = self.BASE + offset
                if repeat:
                    devices._reads += 1
                    devices._polls[(pc, address, 2)] = (value, repeat)
                    devices._recent.append(('read', address, 2, value, repeat, True,
                                            pc, cpsr, self._time, self._elapsed))
                    self.fast_reads += 1
                else:
                    writes = getattr(self.machine, 'repeat_writes', None)
                    if writes is None:
                        raise RuntimeError('OT715 counter history has an unauthorized store')
                    known = writes.record(offset, pc, cpsr, value)
                    devices.__dict__['writes'] += 1
                    devices._polls.clear()
                    devices._recent.append(('write', address, 2, value, 1, known,
                                            pc, cpsr, self._time, self._elapsed))
        # Pending/mask/config mutations and begin_slice already refresh IRQ
        # eligibility. Publishing history only needs the serialized mirror;
        # recomputing all source routes on every empty flush adds host work.
        self.machine.irq.__dict__['gate_depth'] = self.cache.counter.value

    def before_write(self):
        self.flush()
        if self.enabled:
            self.cache.clear_counter_polls()

    def _original_code(self, pc, size):
        # Confirm against the external image, not mutable executable RAM alone.
        # Low ARM vector/gate routines originate in the first vector page.
        if 0 <= pc and pc + size <= 0x1000:
            offset = 0x200000 + pc
        elif 0x03C00000 <= pc and pc + size <= 0x04000000:
            offset = pc - 0x03A00000
        elif 0x03200000 <= pc and pc + size <= 0x03600000:
            offset = pc - 0x03000000
        else:
            return None
        return self.machine.firmware.data[offset:offset + size]

    def observe(self, address, width, value):
        if (not self.running or not self.enabled or width != 2
                or address not in self.OPERATIONS or self.machine.pending is not None
                or not self.machine.irq_boundary.running or self.machine.irq_boundary.replaying):
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        size = 2 if cpsr & 32 else 4
        code = self._original_code(pc, size)
        if code is None or len(code) != size or self.machine.read(pc, size) != code:
            return
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8800
            rn = (opcode >> 3) & 7
            addend = ((opcode >> 6) & 31) * 2
        else:
            valid = opcode & 0xFFF00FFF == 0xE1D000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            addend = 0
        if not valid or cpu.reg(rn) + addend != address:
            return
        repeat = self.machine.devices._polls[(pc, address, width)][1]
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, arm_const.UC_ARM_REG_PC])
        self.cache.learn_counter(offset=address - self.BASE, pc=pc, cpsr=cpsr,
            code=code, address_register=registers[rn], address_addend=addend,
            operation=self.OPERATIONS[address], value=value, repeat=repeat)

    def close(self):
        self.end_slice()
        if self.enabled:
            self.machine.irq.bind_gate_counter(None)
        if isinstance(self.cache, CounterMMIORead):
            self.cache.before_slow = None
        self.enabled = False

    def snapshot(self):
        self.flush()
        return dict(supported=self.supported, enabled=self.enabled, fast_reads=self.fast_reads,
                    learned_rules=self.cache.counter.rule_count if self.enabled else 0,
                    poll_sites=self.cache.counter.poll_count if self.enabled else 0,
                    scope='proved original aligned LDRH IRQ-gate transactions')
