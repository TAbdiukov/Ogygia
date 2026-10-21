"""Native host reads of proved, side-effect-free DSP-window halfwords.

Every original load still executes. The board clock advances only between CPU
slices. Clock views remain constant; the action countdown and ready snapshot
are refreshed/revoked after their real programming stores. Zero snapshot reads
retain their complete committed poll/wake path.
"""
from unicorn import arm_const

from .dsp import DspControl
from .frame_timer import FrameTimer
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE

_DSP_READ = DspControl.read
_TIMER_READ = FrameTimer.read


class DspReadCache:
    BASE = 0x06000000
    CLOCK_ADDRESSES = (DspControl.FRAME_COUNTER_LOW, DspControl.FRAME_COUNTER_HIGH,
                      DspControl.FRAME_T1, DspControl.FRAME_T2, DspControl.FRAME_T3)
    ACTION_ADDRESSES = (FrameTimer.ACTION_COUNT_LOW, FrameTimer.ACTION_COUNT_HIGH)
    ACTION_SITES = {FrameTimer.ACTION_COUNT_LOW: (0x8808, 0x880C),
                    FrameTimer.ACTION_COUNT_HIGH: (0x880A,)}
    COUNT_ADDRESSES = (FrameTimer.COUNT_LOW, FrameTimer.COUNT_HIGH)
    COUNT_SITES = {FrameTimer.COUNT_LOW: (0xBAB8, 0xBB84),
                   FrameTimer.COUNT_HIGH: (0xBABA, 0xBB88)}
    ADDRESSES = CLOCK_ADDRESSES + ACTION_ADDRESSES + COUNT_ADDRESSES
    REGISTERS = tuple(getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)) + (
        arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, arm_const.UC_ARM_REG_PC)

    def __init__(self, machine, cache):
        self.machine, self.cache = machine, cache
        passive = (getattr(machine, '_input_trace', None) is None or
                   type(machine.dsp.trace).__dict__.get('deferred_events') is True)
        self.supported = (bool(getattr(cache, 'scalar_reads_available', False))
            and len(machine.firmware.data) == EXPECTED_SIZE
            and machine.firmware.sha256 == EXPECTED_SHA256
            and not machine.devices.trace_mmio and passive)
        self.running = False
        self.fast_reads = 0
        self._published = {}
        self._value_inputs = None

    @property
    def enabled(self):
        gate = self.machine.irq_gate_reads
        return self.supported and gate is not None and gate.enabled

    def begin_slice(self):
        self.running = False
        if not self.supported:
            return
        self.cache.end_scalar_reads()
        if not self.enabled or self.machine.irq_boundary.replaying or not self.machine.dsp.offline:
            self.cache.invalidate_scalar_reads()
            self._published = {}
            self._value_inputs = None
            return
        dsp = self.machine.dsp
        read = getattr(dsp, 'read', None)
        frames = dsp.ticks // dsp.phase_ticks // 8
        # Keep the original lazy rollover trap at the read, not at slice entry.
        if (getattr(read, '__func__', None) is not _DSP_READ
                or getattr(read, '__self__', None) is not dsp
                or frames >= 1326 * 2048 or any(self.machine.devices._device(address, 2) is not dsp
                                       for address in self.CLOCK_ADDRESSES)):
            self.cache.invalidate_scalar_reads()
            self._published = {}
            self._value_inputs = None
            return
        timer = self.machine.frame_timer
        read = getattr(timer, 'read', None)
        timer_reads = (getattr(read, '__func__', None) is _TIMER_READ
                       and getattr(read, '__self__', None) is timer)
        action_owned = timer.offline and timer_reads and all(self.machine.devices._device(address, 2) is timer
                                             for address in self.ACTION_ADDRESSES)
        action_remaining = timer.action_remaining if action_owned else None
        count_owned = timer.offline and timer_reads and all(self.machine.devices._device(address, 2) is timer
                                            for address in self.COUNT_ADDRESSES)
        remaining = timer.remaining if count_owned else None
        frame_word = None
        if (dsp.frame_word != 0 and
                self.machine.devices._device(dsp.FRAME_STATUS, 2) is dsp):
            frame_word = dsp.frame_word
        inputs = (frames, action_owned, action_remaining, count_owned, remaining)
        # These device inputs and all ownership guards above are checked on
        # every interval. Equal inputs only reuse their derived publication;
        # live instruction/CPSR/address checks still run at every native load.
        if (type(frames) is int and
                (action_remaining is None or type(action_remaining) is int) and
                (remaining is None or type(remaining) is int) and
                (frame_word is None or type(frame_word) is int) and
                inputs == self._value_inputs):
            if frame_word is None:
                if dsp.FRAME_STATUS in self._published:
                    self.cache.invalidate_scalar_reads()
                    self._published.pop(dsp.FRAME_STATUS)
            elif self._published.get(dsp.FRAME_STATUS) != frame_word:
                self.cache.publish_scalar_values(((dsp.FRAME_STATUS-self.BASE, frame_word),))
                self._published[dsp.FRAME_STATUS] = frame_word
            self.cache.resume_scalar_reads()
            self.running = True
            return
        t2 = frames % 26
        values = (frames & 0xffff, (frames >> 16) & 0xffff, frames // 1326,
                  (t2 % 13) | ((t2 // 13) << 4) | ((t2 // 13) << 8), frames % 51)
        published = dict(zip(self.CLOCK_ADDRESSES, values))
        if action_owned:
            published[FrameTimer.ACTION_COUNT_LOW] = (
                0 if action_remaining is None else action_remaining & 0xffff)
            published[FrameTimer.ACTION_COUNT_HIGH] = (
                0x8000 if action_remaining is None else (action_remaining >> 16) & 0xffff)
        if count_owned:
            published[FrameTimer.COUNT_LOW] = 0 if remaining is None else remaining & 0xffff
            published[FrameTimer.COUNT_HIGH] = (
                0x8000 if remaining is None else (remaining >> 16) & 0xffff)
        if frame_word is not None:
            published[dsp.FRAME_STATUS] = frame_word
        # The device values are freshly derived above. Most intervals retain
        # the same whole-frame clock/action values. Reuse only those identical
        # proofs; publish changed values and revoke absent ones before any CPU
        # instruction. This changes host transport work, never board time.
        retired = tuple(address-self.BASE for address in self._published if address not in published)
        if retired:
            # An unavailable owner/value may have taken ordinary reads while
            # inactive. Discard consumers so their next accepted slow read
            # relearns current diagnostic repetition as well as the value.
            self.cache.invalidate_scalar_reads()
        changed = tuple((address-self.BASE, value) for address, value in published.items()
                        if self._published.get(address) != value)
        if changed:
            self.cache.publish_scalar_values(changed)
        self._published = published
        self._value_inputs = inputs
        self.cache.resume_scalar_reads()
        self.running = True

    def _action_values(self):
        remaining = self.machine.frame_timer.action_remaining
        return {FrameTimer.ACTION_COUNT_LOW: 0 if remaining is None else remaining & 0xffff,
                FrameTimer.ACTION_COUNT_HIGH: 0x8000 if remaining is None else (remaining >> 16) & 0xffff}

    def _count_values(self):
        remaining = self.machine.frame_timer.remaining
        return {FrameTimer.COUNT_LOW: 0 if remaining is None else remaining & 0xffff,
                FrameTimer.COUNT_HIGH: 0x8000 if remaining is None else (remaining >> 16) & 0xffff}

    def after_write(self, address, width, value):
        if not self.running or width != 2:
            return
        if address == DspControl.FRAME_REQUEST:
            # Neither the released zero nor a newly pending zero can bypass
            # the existing cooperative wait observer. Prior reads are already
            # drained by the architectural write callback.
            # An absent value cannot have learned a new scalar consumer, so
            # repeated request/release stores need no duplicate rule scan.
            if DspControl.FRAME_STATUS in self._published:
                self.cache.clear_scalar_values((DspControl.FRAME_STATUS-self.BASE,))
                self._published.pop(DspControl.FRAME_STATUS)
        elif address == FrameTimer.ACTION_COUNT_HIGH:
            self._value_inputs = None
            # Low writes only latch; the accepted high write commits/disables
            # the real counter and retains its original IRQ/event semantics.
            if all(item in self._published for item in self.ACTION_ADDRESSES):
                values = self._action_values()
                changed = tuple((item-self.BASE, current) for item, current in values.items()
                                if self._published[item] != current)
                self._published.update(values)
                if changed:
                    self.cache.publish_scalar_values(changed)
        elif address == FrameTimer.COUNT_HIGH:
            self._value_inputs = None
            if all(item in self._published for item in self.COUNT_ADDRESSES):
                values = self._count_values()
                changed = tuple((item-self.BASE, current) for item, current in values.items()
                                if self._published[item] != current)
                self._published.update(values)
                if changed:
                    self.cache.publish_scalar_values(changed)

    def end_slice(self):
        self.running = False
        if self.supported:
            self.cache.end_scalar_reads()

    def rebind(self):
        self.end_slice()
        if self.supported:
            self.cache.invalidate_scalar_reads()
        self._published = {}
        self._value_inputs = None

    def _original_code(self, pc, size):
        if (0x5000 <= pc < 0x7000 or pc in (0x8808, 0x880A, 0x880C)
                or any(pc in sites for sites in self.COUNT_SITES.values())):
            offset = pc + 0x507188  # Original scatterloaded DSP/IRQ helpers.
        elif 0x03C00000 <= pc < 0x04000000:
            offset = pc - 0x03A00000
        else:
            return None
        return self.machine.firmware.data[offset:offset + size]

    def observe(self, address, width, value):
        if (not self.running or width != 2 or address not in self._published
                or self.machine.pending is not None or value != self._published[address]):
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        # The component getters have an explicit native-consumer contract.
        sites = self._sites(address)
        if sites is not None and (not cpsr & 32 or pc not in sites):
            return
        size = 2 if cpsr & 32 else 4
        code = self._original_code(pc, size)
        if code is None or len(code) != size or self.machine.read(pc, size) != code:
            return
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xf800 == 0x8800
            rn, addend = (opcode >> 3) & 7, ((opcode >> 6) & 31) * 2
        else:
            valid = opcode & 0xfff00fff == 0xe1d000b0
            rn, rd, addend = (opcode >> 16) & 15, (opcode >> 12) & 15, 0
            valid = valid and rn != 15 and rd != 15
        if not valid or cpu.reg(rn) + addend != address:
            return
        repeat = self.machine.devices._polls[(pc, address, width)][1]
        self.cache.learn_scalar_read(offset=address-self.BASE, pc=pc, cpsr=cpsr,
            code=code, address_register=self.REGISTERS[rn], address_addend=addend,
            value=value, repeat=repeat, stable_across_writes=True)

    def record(self, address, pc, cpsr, value):
        sites = self._sites(address)
        if (address not in self._published or value != self._published[address]
                or sites is not None and (not cpsr & 32 or pc not in sites)):
            raise RuntimeError('OT715 DSP native read lost its slice/consumer proof')
        self.fast_reads += 1

    def _sites(self, address):
        if address == DspControl.FRAME_STATUS:
            return (0x544A,)
        return self.COUNT_SITES.get(address,
            self.ACTION_SITES.get(address, self.machine.dsp.COMPONENT_READ_SITES.get(address)))

    def close(self):
        self.rebind()
