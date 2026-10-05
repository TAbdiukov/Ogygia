"""Host policies for one proved, unchanged DSP snapshot poll.

Original instructions still run. Authorization lasts only until the next
device boundary or bus transaction. Diagnostic counts and sampled trace rows
remain identical for callback caching. Optional elapsed pacing ends a CPU
slice at the poll load's committed successor; it does not equate that smaller
amount of CPU work with a complete instruction quantum or advance any device.
"""
from unicorn.arm_const import UC_ARM_REG_R3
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
        # Install before translation; adding a hook only after the read would
        # miss an already translated loop. Inactive native gates avoid Python.
        self._wait_gate = machine.cpu.native_hooks.pending_code_hook(
            machine.uc, self._committed_wait)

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
        count = self.cache.drain()
        if disarm:
            self.cache.disarm()
            self._wait_gate.disarm()
            self._waiting = None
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
        self.cooperative_yields += 1
        machine.pending = ('device_wait', dict(source='dsp_snapshot', pc=address,
                                              poll_pc=self.PC, due=dsp.frame_due,
                                              remaining_ticks=dsp.frame_due - dsp.ticks))
        uc.emu_stop()

    def snapshot(self):
        self.flush()
        return dict(enabled=self.enabled, backend=self.cache.backend,
                    scope='unchanged DSP snapshot read at original Thumb PC 0x544a',
                    max_cached_reads=self.MAX_READS,
                    cooperative_yields=self.cooperative_yields,
                    cooperative_policy='elapsed-only slice end after committed poll load')

    def close(self):
        """Release the retired slice observer without losing read accounting."""
        self.flush()
        self.enabled = self.cooperative = False
        self._wait_gate.close()
