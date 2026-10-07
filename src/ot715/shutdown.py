"""Original final DSP TX and native counter fallback before power removal.

0129 is not a sound or an acknowledgement. The virtual DSP retires only the
owned transmit; C38D60 still waits for its original A0-or-counter-four exit.
"""
from phoneemu.errors import Trap


SHUTDOWN_POLICY = 'ot715-native-0129-tx-counter4-power-cut-v1'


class NativeShutdown:
    PACKET = (0x0129,)
    PRODUCER = 0x03C38D8E
    SENT = 0x03C38D92
    WAIT = 0x03C38D96
    EXIT = 0x03C38DCA
    COPY = 0x57C6
    POWER = 0x03C0B292
    TERMINAL = POWER + 2
    COUNTER = 0x03085048
    COUNTER_PERIOD = 0x00297000
    REASON = 0x030008D0
    RING = 0x0307EC98
    RING_END = 0x0307EF90
    DELAY = 2
    RETIRED_CODE_RANGES = ((0x5000, 0xCDB8),)
    ROM_RANGES = (
        (0x03C1C408, 0x03C1C5A8, -0x03A00000),
        (0x03C38D60, 0x03C38DE4, -0x03A00000),
        (0x03C413D0, 0x03C413E0, -0x03A00000),
        (0x03C41660, 0x03C41670, -0x03A00000),
        (0x03C419A0, 0x03C419B0, -0x03A00000),
        (0x03C41A00, 0x03C41A10, -0x03A00000),
        (0x03C25176, 0x03C252F0, -0x03A00000),  # Includes cleanup copier and its literal bounds.
        (0x03C0B274, 0x03C0B334, -0x03A00000),
        (0x03C39130, 0x03C39150, -0x03A00000),
    )
    COPIED_RANGES = ((0x5754, 0x5948, 0x507188),
                     (0xC5F4, 0xC60C, 0x507188),
                     (0x9400, 0x94D4, 0x507188),  # Original419A0/41A00 targets and literals.
                     (0x5F80, 0x64B8, 0x507188))

    def __init__(self, machine, guard):
        self.machine, self.guard = machine, guard
        # (producer SP, original source, reason, copied ring destination).
        self.owner = None
        self.sent = self.reserved = self.completed = 0
        self.wait_counter = self.wait_deadline = None
        self.exit_kind = self.exit_counter = None
        self.requested = self.powered_off = False
        self.power_cpu = None
        self.hooks = [machine._code_hook(callback, pc) for callback, pc in (
            (self.observe_producer, self.PRODUCER), (self.observe_copy, self.COPY),
            (self.observe_sent, self.SENT), (self.observe_wait, self.WAIT),
            (self.observe_exit, self.EXIT), (self.observe_terminal, self.TERMINAL))]

    @classmethod
    def handles(cls, packet):
        return (type(packet) is tuple and len(packet) == 1
                and type(packet[0]) is int and packet == cls.PACKET)

    def _fail(self, message):
        raise Trap('OT715 native shutdown ' + message)

    def _code(self, *, copied=True):
        image = self.machine.firmware.data
        ranges = self.ROM_RANGES + (self.COPIED_RANGES if copied else ())
        for start, end, delta in ranges:
            expected = image[start + delta:end + delta]
            if len(expected) != end-start or self.machine.read(start, end-start) != expected:
                self._fail(f'original code changed at {start:#010x}')

    def _owner(self):
        owner = self.owner
        if (type(owner) is not tuple or len(owner) != 4
                or any(type(v) is not int for v in owner)):
            self._fail('has no typed original producer/copy owner')
        sp, source, reason, copied = owner
        if (not 0x03000000 <= sp <= 0x030FFFC0 or sp & 3 or source != sp+12
                or not 0 <= reason <= 0xFFFF
                or copied != 0 and (copied & 1 or not self.RING <= copied < self.RING_END)):
            self._fail('producer/copy owner is outside its native bounds')
        return owner

    def observe_producer(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        if self.owner is not None:
            self._fail('final command cannot be published twice')
        self._code()
        sp = cpu.reg(13)
        # Original kernel event1382 invokes C38D60. Its saved LR remains in
        # the original eight-word prologue, not a synthesized call completion.
        if (cpu.cpsr & 0x3F != 0x33 or sp & 3
                or not 0x03000000 <= sp <= 0x030FFFC0
                or cpu.reg(0) != sp+12 or cpu.reg(1) != 1
                or m.read(sp+12, 2) != b'\x29\x01'
                or m.u32(sp+28) != 0x03C1C42F):
            self._fail('0129 lacks its original kernel shutdown producer')
        self.owner = (sp, sp+12, int.from_bytes(m.read(self.REASON, 2), 'little'), 0)
        m.trace('dsp', 'shutdown_command_produced', source=sp+12,
                reason=self.owner[2], **m.context())

    def observe_copy(self, uc, address, size, data):
        if self.owner is None:
            return  # Shared halfword copier serves many unrelated commands.
        m, cpu = self.machine, self.machine.cpu
        sp = cpu.reg(13)
        if m.u32(sp+28) != self.SENT+1:
            return
        self._code()
        producer_sp, source, reason, copied = self._owner()
        destination = cpu.reg(4)
        if (copied or cpu.cpsr & 0x3F != 0x33 or sp+32 != producer_sp
                or m.u32(sp+4) != source or m.u32(sp+8) != 1
                or cpu.reg(5) != self.RING+0x300 or cpu.reg(6) != self.RING+0x2C0
                or destination & 1 or not self.RING <= destination < self.RING_END
                or m.read(source, 2) != b'\x29\x01'
                or m.read(destination, 2) != b'\x29\x01'):
            self._fail('0129 lacks its original one-halfword ring copy')
        self.owner = (producer_sp, source, reason, destination)

    def observe_sent(self, uc, address, size, data):
        self._code()
        sp, source, reason, copied = self._owner()
        if self.sent or not copied or self.machine.cpu.reg(13) != sp or self.machine.cpu.reg(0) != 0:
            self._fail('0129 original queue call did not return zero')
        self.sent = 1

    def observe_wait(self, uc, address, size, data):
        self._code()
        sp, source, reason, copied = self._owner()
        cpu = self.machine.cpu
        counter = cpu.reg(0)
        if (self.sent != 1 or self.wait_counter is not None or cpu.reg(13) != sp
                or cpu.reg(5) != self.COUNTER or not 0 <= counter < self.COUNTER_PERIOD):
            self._fail('counter-four wait lacks its original queue/clock context')
        self.wait_counter = counter
        self.wait_deadline = (counter+4) % self.COUNTER_PERIOD

    def observe_exit(self, uc, address, size, data):
        self._code()
        sp, source, reason, copied = self._owner()
        m, cpu = self.machine, self.machine.cpu
        if (self.completed != 1 or self.exit_kind is not None or cpu.reg(13) != sp
                or cpu.reg(5) != self.COUNTER or cpu.reg(4) != self.wait_deadline
                or self.wait_counter is None):
            self._fail('native wait exit lacks its completed TX/counter owner')
        counter = m.u32(self.COUNTER)
        reply = m.u32(sp+8)
        is_a0 = (0x03000000 <= reply < 0x030FFFFE
                 and int.from_bytes(m.read(reply, 2), 'little') & 0xFF == 0xA0)
        if not 0 <= counter < self.COUNTER_PERIOD or not (is_a0 or counter >= self.wait_deadline):
            self._fail('native wait exited before A0 or its original counter deadline')
        self.exit_kind, self.exit_counter = ('native_a0' if is_a0 else 'native_counter4'), counter
        m.trace('power', 'shutdown_native_wait_exit', kind=self.exit_kind,
                counter=counter, deadline=self.wait_deadline, reason=reason, **m.context())

    def validate(self, packet, sources):
        self._code()
        if not self.handles(packet):
            self._fail('unsupported command')
        sp, source, reason, copied = self._owner()
        expected = {0: (copied, 0x0129)}
        if not copied or sources != expected:
            self._fail('0129 transmitted source differs from its original ring copy')
        if self.reserved:
            if self.completed:
                self._fail('completed final command cannot be replayed')
            return True  # Source bytes may be reused after the reservation.
        m, cpu = self.machine, self.machine.cpu
        if (self.sent != 1 or cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(5) != 1 or cpu.reg(6) != 2 or cpu.reg(13) & 3
                or m.u32(cpu.reg(13)+20) != 0x63B5
                or not m.frame_timer.service_snapshot_open
                or m.read(copied, 2) != b'\x29\x01'
                or type(m.dsp_mailbox.reply_ticks) is not int or m.dsp_mailbox.reply_ticks != self.DELAY):
            self._fail('0129 lacks its original one-command publication')
        return True

    def submitted(self, packet, sources):
        self.validate(packet, sources)
        if self.reserved:
            self._fail('0129 already reserved')
        self.reserved = 1

    def finish(self, packet):
        self._code()
        if not self.handles(packet) or self.reserved != 1 or self.completed:
            self._fail('TX completion has no one-use original reservation')
        self.completed = 1

    def request_power_cut(self):
        sp, source, reason, copied = self._owner()
        # Original C251E6 calls C252CC after the native wait has exited. That
        # copier preserves03000000..03007DB8 at5000..CDB8, retiring the queue
        # and receive code. Only the immutable final ROM route remains live.
        self._code(copied=False)
        m, cpu = self.machine, self.machine.cpu
        dsp = m.dsp
        auxiliary_off = dsp.aux_power_running is False
        if dsp.aux_power_due is None:
            auxiliary_off = auxiliary_off and dsp.aux_power_target is None
        else:
            # Original B27E writes0010 even when status bit1 is already clear.
            # The native poll can proceed before that redundant OFF's two-tick
            # board delay expires; command0001 retires it without a completion.
            auxiliary_off = (auxiliary_off and dsp.aux_power_target is False
                             and type(dsp.power_control) is int and dsp.power_control == 0x10
                             and type(dsp.aux_power_ticks) is int and dsp.aux_power_ticks == self.DELAY
                             and type(dsp.ticks) is int and dsp.ticks >= 0
                             and type(dsp.aux_power_due) is int
                             and dsp.ticks < dsp.aux_power_due <= dsp.ticks+self.DELAY)
        if (self.completed != 1 or self.exit_kind not in ('native_a0', 'native_counter4')
                or self.requested or self.powered_off or cpu.reg(15) != self.POWER
                or cpu.cpsr & 0x3F != 0x33 or cpu.reg(0) != 1
                or cpu.reg(4) != 0x060028C0 or cpu.reg(5) != 0x06000800
                or m.u32(cpu.reg(13)+12) != 0x03C25243
                or int.from_bytes(m.read(self.REASON, 2), 'little') != reason
                or not auxiliary_off):
            self._fail('power cut lacks its exact completed native shutdown route')
        self.power_cpu = cpu.snapshot()
        self.requested = True

    def observe_terminal(self, uc, address, size, data):
        if not self.requested:
            return
        self._code(copied=False)
        current = self.machine.cpu.snapshot()
        if (current['registers'][:15] != self.power_cpu['registers'][:15]
                or current['cpsr'] != self.power_cpu['cpsr']):
            self._fail('power command changed CPU state before its committed successor')
        self.requested, self.powered_off = False, True
        self.machine.trace('power', 'phone_powered_off', reason=self.owner[2],
                counter=self.exit_counter, wait=self.exit_kind,
                confidence='VERIFIED OBSERVATION native command1 and terminal branch; physical power effects unresolved',
                **self.machine.context())
        audio = getattr(self.machine, 'host_audio', None)
        if audio is not None:
            audio.close()  # Host presentation retires; no emulated reply or callback.
        self.machine.pending = ('stop', 'powered_off')
        uc.emu_stop()

    def validate_state(self):
        # Pending queue/TX/wait states still require original copied code.
        # A proved native wait exit owns the final ROM-only cleanup route;
        # its subsequent RAM preservation legitimately overwrites low code.
        self._code(copied=self.owner is not None and self.exit_kind is None)
        if any(type(value) is not int or value not in (0, 1)
               for value in (self.sent, self.reserved, self.completed)):
            self._fail('saved TX counters are invalid')
        if type(self.requested) is not bool or type(self.powered_off) is not bool:
            self._fail('saved power flags are invalid')
        if self.requested and self.powered_off:
            self._fail('saved power request and committed terminal cannot overlap')
        if not self.completed <= self.reserved <= self.sent:
            self._fail('saved TX counters have an impossible order')
        if self.owner is None:
            if (self.sent or self.reserved or self.completed or self.requested or self.powered_off
                    or any(value is not None for value in (self.wait_counter, self.wait_deadline,
                              self.exit_kind, self.exit_counter, self.power_cpu))):
                self._fail('saved state invented shutdown without its native producer')
            box = self.machine.dsp_mailbox
            if box.packet == self.PACKET or box.active == self.PACKET:
                self._fail('saved final command lost its original producer owner')
            return
        sp, source, reason, copied = self._owner()
        if self.sent and not copied:
            self._fail('saved queue return has no original copy')
        if not self.reserved:
            m = self.machine
            if (m.read(source,2) != b'\x29\x01' or m.u32(sp+28) != 0x03C1C42F
                    or int.from_bytes(m.read(self.REASON,2),'little') != reason
                    or copied and m.read(copied,2) != b'\x29\x01'):
                self._fail('saved unsubmitted command changed its live original producer/copy')
        if self.wait_counter is not None:
            if (type(self.wait_counter) is not int or not 0 <= self.wait_counter < self.COUNTER_PERIOD
                    or type(self.wait_deadline) is not int
                    or self.wait_deadline != (self.wait_counter+4) % self.COUNTER_PERIOD or not self.sent):
                self._fail('saved native counter deadline is invalid')
        elif self.wait_deadline is not None or self.exit_kind is not None:
            self._fail('saved wait outcome has no original counter read')
        if self.exit_kind is not None:
            if (self.exit_kind not in ('native_a0', 'native_counter4') or not self.completed
                    or type(self.exit_counter) is not int or not 0 <= self.exit_counter < self.COUNTER_PERIOD
                    or self.exit_kind == 'native_counter4' and self.exit_counter < self.wait_deadline):
                self._fail('saved native wait outcome is invalid')
        elif self.exit_counter is not None or self.requested or self.powered_off:
            self._fail('saved power removal preceded the native wait exit')
        box = self.machine.dsp_mailbox
        if self.reserved and not self.completed:
            words = self.guard.transmitted_words
            if (type(words) is not dict or words != {0: (copied, 0x0129)}
                    or any(type(k) is not int or type(v) is not tuple or len(v) != 2
                           or any(type(n) is not int for n in v) for k,v in words.items())):
                self._fail('saved reservation lost its exact transmitted source')
            staged = {0: 0x0129}
            if (type(box.staged) is not dict or box.staged != staged
                    or any(type(k) is not int or type(v) is not int for k,v in box.staged.items())
                    or box.reply_ticks != self.DELAY or type(box.reply_ticks) is not int
                    or type(box.ticks) is not int or box.ticks < 0
                    or type(box.header) is not int or not 0x0100 <= box.header <= 0x01FF
                    or type(box.control) is not int or type(box.sequence) is not int
                    or not 0 <= box.sequence <= 0xFF):
                self._fail('saved reservation changed staged words or transport delay')
            if box.packet is not None:
                if (not self.handles(box.packet) or box.active is not None or box.due is not None
                        or box.header & 0xFF != box.sequence):
                    self._fail('saved staged final command has invalid mailbox ownership')
            elif (not self.handles(box.active) or type(box.due) is not int
                  or not box.ticks < box.due <= box.ticks+self.DELAY or box.control != 0x0101
                  or box.header & 0xFF != (box.sequence-1) & 0xFF):
                self._fail('saved active final command has invalid bounded mailbox ownership')
        elif self.completed and (box.packet == self.PACKET or box.active == self.PACKET):
            self._fail('saved completed final command was resubmitted')
        if self.requested or self.powered_off:
            if (self.machine.dsp.aux_power_running is not False
                    or self.machine.dsp.aux_power_due is not None
                    or self.machine.dsp.aux_power_target is not None):
                self._fail('saved terminal retained an auxiliary transition after power removal')
            if (type(self.power_cpu) is not dict or type(self.power_cpu.get('registers')) is not list
                    or len(self.power_cpu['registers']) != 16
                    or any(type(v) is not int for v in self.power_cpu['registers'])
                    or type(self.power_cpu.get('cpsr')) is not int):
                self._fail('saved power command lacks its exact CPU owner')
            current = self.machine.cpu.snapshot()
            registers = self.power_cpu['registers']
            if (registers[15] != self.POWER or self.power_cpu['cpsr'] & 0x3F != 0x33
                    or registers[0] != 1 or registers[4] != 0x060028C0
                    or registers[5] != 0x06000800 or registers[13] & 3
                    or not 0x03000000 <= registers[13] <= 0x030FFFC0):
                self._fail('saved power command has an unverified native register owner')
            if (current['registers'][:15] != self.power_cpu['registers'][:15]
                    or current['cpsr'] != self.power_cpu['cpsr']
                    or (current['registers'][15] != self.TERMINAL if self.powered_off else
                        current['registers'][15] not in (self.POWER, self.TERMINAL))
                    or self.machine.dsp.power_control != 1):
                self._fail('saved terminal power state changed its committed native CPU/MMIO state')
        elif self.power_cpu is not None:
            self._fail('saved power CPU has no requested or committed terminal')

    def retired_code_ranges(self):
        """Only a fully validated committed terminal owns retired low code.

        Other endpoint validators must still prove their completed histories
        and check every original byte outside the native preservation copy.
        """
        if self.powered_off is False:
            return ()
        self.validate_state()
        return self.RETIRED_CODE_RANGES

    def snapshot(self):
        return dict(policy=SHUTDOWN_POLICY, owner=self.owner, sent=self.sent,
                    reserved=self.reserved, completed=self.completed,
                    wait_counter=self.wait_counter, wait_deadline=self.wait_deadline,
                    exit_kind=self.exit_kind, exit_counter=self.exit_counter,
                    requested=self.requested, powered_off=self.powered_off,
                    limitation='TX only; no synthesized A0/status; native counter-four fallback remains active')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks = []
