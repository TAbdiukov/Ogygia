"""Host policies for one proved, unchanged DSP snapshot poll.

Original instructions still run. Authorization lasts only until the next
device boundary or bus transaction. Diagnostic counts and sampled trace rows
remain identical for callback caching. Optional elapsed pacing ends a CPU
slice at the poll load's committed successor; it does not equate that smaller
amount of CPU work with a complete instruction quantum or advance any device.
"""
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R3
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE


class PollReadCache:
    BASE, ADDRESS, PC = 0x06000000, 0x06006028, 0x544A
    # A finite callback batch may span many original iterations. The next
    # diagnostic trace/warning/blocker boundary independently clips it, and
    # every slice or device transaction still drains and disarms the cache.
    MAX_READS = 4096
    # Original copied bootstrap: LDRH r1,[r3,#8]; LSRS r5,r1,#15; BEQ poll.
    CODE = bytes.fromhex('1989cd0bfcd0')

    def __init__(self, machine, cache):
        self.machine, self.cache = machine, cache
        self.enabled = (len(machine.firmware.data) == EXPECTED_SIZE
                        and machine.firmware.sha256 == EXPECTED_SHA256)
        self.supported = self.enabled
        self.row = None
        self.cooperative = False
        self._waiting = None
        self.cooperative_yields = 0
        self.native_wait_enabled = True
        self.native_reads = 0
        self._native_proof = None
        self._native_configured = False
        # Install before translation; adding a hook only after the read would
        # miss an already translated loop. Inactive native gates avoid Python.
        self._wait_gate = machine.cpu.native_hooks.pending_code_hook(
            machine.uc, self._committed_wait)
        factory = getattr(machine.cpu.native_hooks, 'committed_zero_poll', None)
        self._native_wait = factory(cache, self._wait_gate) if factory else None

    def begin_slice(self, *, cooperative=False):
        """Select the OT elapsed policy before running original instructions.

        Deterministic execution leaves this disabled. Its caller owns board
        deadlines, interrupt delivery and compare-counter work accounting.
        """
        if type(cooperative) is not bool:
            raise ValueError('OT715 cooperative poll selection must be boolean')
        self.flush()
        self.cooperative = cooperative

    def flush(self, *, disarm=True):
        # Public poll observers may run at the load's committed successor.
        # Publish its already accepted read before revoking the board epoch.
        if self._native_proof is not None:
            gate = getattr(self.machine, 'irq_gate_reads', None)
            if gate is not None:
                gate.flush()
        count = self.cache.drain()
        if disarm:
            self.cache.disarm()
            self._wait_gate.disarm()
            self._waiting = None
            if self._native_wait is not None:
                self._native_wait.disarm()
                self._native_wait.consume()
                latch = getattr(self.machine, 'snapshot_latch', None)
                # Known bus callbacks cannot change the interval clock or
                # mapping policy. Retain only the inactive prepared guard for
                # a future real request; an opaque observer revokes the latch
                # before entering Python. No pending wait survives this flush.
                if (latch is None or not latch.running or latch.native is None
                        or not latch.native.active):
                    self._native_proof = None
        if count:
            if self.row is None:
                raise RuntimeError('OT715 cached reads have no diagnostic origin')
            devices = self.machine.devices
            row = self.row
            key = row['pc'], row['address'], row['width']
            previous, repeat = devices.polls[key]
            if previous != row['value']:
                raise RuntimeError('OT715 cached read value changed before accounting')
            devices.reads += count
            devices.polls[key] = previous, repeat + count
            # Earlier rows would be evicted from the fixed-size ring anyway.
            for n in range(max(1, count - devices._recent.maxlen + 1), count + 1):
                devices.record_cached(dict(row, repeat=repeat + n))
        if disarm or not self.cache.active:
            self.row = None

    def before_cpu(self):
        """Publish a fresh device predicate after the native bus is enabled."""
        if self._native_wait is not None:
            self._native_wait.disarm()
            self._native_wait.consume()
            self._native_proof = None
        self._prime_native()

    def after_write(self, address, width, value):
        # A request and its first load commonly occur inside the same slice.
        # Prime only after the real device has accepted that exact store.
        if address == self.machine.dsp.FRAME_REQUEST and width == 2 and value == 1:
            self._prime_native()

    def prepare_request(self):
        """Prepare the same poll proof before a possible native request store."""
        if (self._native_wait is None or self._waiting is not None
                or self._native_wait.read_proof is not None or not self.enabled
                or not self.cooperative or not self.native_wait_enabled):
            return False
        if self._native_proof is None or self._native_proof['ticks'] != self.machine.dsp.ticks:
            self._prime_native(future=True)
        if self._native_proof is not None:
            dsp = self.machine.dsp
            pending = (dsp.frame_requested and dsp.frame_word == 0
                       and dsp.frame_due is not None and dsp.frame_due > dsp.ticks)
            self._native_proof['due'] = dsp.frame_due
            if pending:
                self._native_wait.authorize_read()
        return self._native_proof is not None

    def record_request(self, *, ticks, due):
        if self._native_proof is not None:
            if self._native_proof['ticks'] != ticks:
                raise RuntimeError('OT715 native request changed its prepared poll interval')
            self._native_proof['due'] = due

    def _prime_native(self, *, future=False):
        machine, dsp = self.machine, self.machine.dsp
        gate = getattr(machine, 'irq_gate_reads', None)
        boundary = getattr(machine, 'irq_boundary', None)
        if (self._native_wait is None or not self.native_wait_enabled
                or not self.enabled or not self.cooperative
                or gate is None or not gate.running
                or boundary is None or boundary.replaying
                or machine.devices.trace_mmio or machine.pending is not None
                or not dsp.offline
                or machine.devices._device(self.ADDRESS, 2) is not dsp
                or machine.read(self.PC, len(self.CODE)) != self.CODE):
            return
        pending = (dsp.frame_requested and dsp.frame_word == 0
                   and dsp.frame_due is not None and dsp.frame_due > dsp.ticks)
        if not pending and not future:
            return
        repeat = machine.devices._polls.get((self.PC, self.ADDRESS, 2), (None, 0))
        count = repeat[1] if repeat[0] == 0 else 0
        if self._native_configured:
            epoch = self._native_wait.rearm_prepared(repeat=count, authorize=pending)
        else:
            epoch = self._native_wait.arm(offset=self.ADDRESS-self.BASE,
                pc=self.PC, code=self.CODE, address_register=UC_ARM_REG_R3,
                address_addend=8, result_register=UC_ARM_REG_R1,
                repeat=count, authorize=pending)
            self._native_configured = epoch is not None
        if epoch is not None:
            self._native_proof = dict(epoch=epoch, ticks=dsp.ticks, due=dsp.frame_due)

    def record(self, address, pc, cpsr, value):
        """Validate and publish an original zero load from the ordered journal."""
        proof = self._native_proof
        accepted = self._native_wait.read_proof if self._native_wait is not None else None
        if (proof is None or address != self.ADDRESS or pc != self.PC
                or not cpsr & 32 or value != 0 or accepted is None
                or accepted['epoch'] != proof['epoch'] or accepted['cpsr'] != cpsr):
            raise RuntimeError('OT715 native DSP poll lost its device proof')
        self.native_reads += 1

    def finish_cpu(self):
        """Translate a committed native stop into the existing scheduler wait."""
        if self._native_wait is None:
            return
        # History must be visible before consuming its epoch authorization.
        gate = getattr(self.machine, 'irq_gate_reads', None)
        if gate is not None:
            gate.flush()
        result = self._native_wait.consume()
        if result is not None and result['committed']:
            if result['error']:
                raise RuntimeError('OT715 native DSP poll failed at its committed boundary')
            proof = self._waiting_proof(result)
            machine, dsp = self.machine, self.machine.dsp
            # The native slot has checked the exact CPU/code context and
            # stopped before LSRS. An earlier Python observer always takes
            # the original full fallback instead. Check the board-owned half
            # of that proof here; do not repeat FFI register reads or stop an
            # engine which has already returned to its scheduler.
            if (proof is None or not self.cooperative or not self.enabled
                    or machine.pending is not None or result['pc'] != self.PC
                    or result['successor'] != self.PC + 2
                    or not dsp.frame_requested or dsp.frame_word != 0
                    or dsp.ticks != proof['ticks'] or dsp.frame_due != proof['due']
                    or dsp.frame_due is None or dsp.frame_due <= dsp.ticks):
                raise RuntimeError('OT715 committed native poll lost its board proof')
            self._publish_wait(result['successor'])
        self._native_wait.disarm()
        self._native_proof = None

    def _waiting_proof(self, result):
        proof = self._native_proof
        if proof is None or proof['epoch'] != result['epoch']:
            return None
        return dict(cpsr=result['cpsr'], ticks=proof['ticks'], due=proof['due'])

    def observe(self, address, width, value):
        machine, dsp = self.machine, self.machine.dsp
        if (not self.enabled
                or address != self.ADDRESS or width != 2 or value != 0
                or not dsp.frame_requested or dsp.frame_due is None
                or dsp.frame_due <= dsp.ticks or dsp.frame_word != value):
            return
        row = machine.devices.last_access
        if (row['pc'] != self.PC or row['state'] != 'Thumb'
                or machine.cpu.reg(3) + 8 != address
                or machine.read(self.PC, len(self.CODE)) != self.CODE):
            return
        if self.cooperative:
            self._waiting = dict(cpsr=machine.cpu.cpsr, ticks=dsp.ticks,
                                 due=dsp.frame_due)
            self._wait_gate.arm()
            return
        if self.cache.backend != 'native':
            return
        repeat = row['repeat']
        threshold = 2 if repeat == 1 else 3 if repeat == 2 else 1 << repeat.bit_length()
        budget = min(self.MAX_READS, threshold - repeat - 1, 65535 - repeat)
        if budget <= 0:
            return
        self.row = row.copy()
        self.cache.arm(address - self.BASE, width, value, self.PC,
                       machine.cpu.cpsr, budget, address_register=UC_ARM_REG_R3,
                       address_addend=8)

    def _committed_wait(self, uc, address, size, data):
        # A native guard miss calls this original observer at the same place
        # in the pending group. Its read still needs the board-owned epoch.
        if self._waiting is None and self._native_wait is not None:
            result = self._native_wait.read_proof
            if result is not None:
                self._waiting = self._waiting_proof(result)
        proof, self._waiting = self._waiting, None
        self._wait_gate.disarm()
        machine, dsp = self.machine, self.machine.dsp
        # LDRH writes r1, leaves flags alone and falls through to LSRS at544C.
        # A cancelled load, exception, changed instruction/base or device
        # transition cannot authorize a wait from an unrelated CPU context.
        if (proof is None or not self.cooperative or not self.enabled
                or machine.pending is not None or address != self.PC + 2 or size != 2
                or machine.cpu.reg(15) != address or machine.cpu.cpsr != proof['cpsr']
                or not machine.cpu.cpsr & 0x20 or machine.cpu.reg(1) != 0
                or machine.cpu.reg(3) + 8 != self.ADDRESS
                or machine.read(self.PC, len(self.CODE)) != self.CODE
                or not dsp.frame_requested or dsp.frame_word != 0
                or dsp.ticks != proof['ticks'] or dsp.frame_due != proof['due']
                or dsp.frame_due is None or dsp.frame_due <= dsp.ticks):
            return
        self._publish_wait(address)
        uc.emu_stop()

    def _publish_wait(self, address):
        self.cooperative_yields += 1
        dsp = self.machine.dsp
        self.machine.pending = ('device_wait', dict(source='dsp_snapshot', pc=address,
            poll_pc=self.PC, due=dsp.frame_due, remaining_ticks=dsp.frame_due-dsp.ticks))

    def snapshot(self):
        self.flush()
        return dict(enabled=self.enabled, backend=self.cache.backend,
                    scope='unchanged DSP snapshot read at original Thumb PC 0x544a',
                    max_cached_reads=self.MAX_READS,
                    cooperative_yields=self.cooperative_yields,
                    native_reads=self.native_reads,
                    cooperative_policy='elapsed-only slice end after committed poll load')

    def close(self):
        """Release the retired slice observer without losing read accounting."""
        self.flush()
        self.enabled = self.cooperative = False
        if self._native_wait is not None:
            self._native_wait.close()
        self._wait_gate.close()
