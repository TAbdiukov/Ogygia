"""Bounded OT-715 power-command pause; native wake/IRQ instructions still run."""
from phoneemu.errors import Trap


class PowerIdle:
    COMMAND_PC = 0x03C0B2E0
    RESUME_PC = COMMAND_PC + 2
    ROUTINE = 0x03C0B298
    ROUTINE_END = 0x03C0B334
    RESTORE_PC = 0x03C0B076
    LOOP_COMMAND_PC = 0x03C0B20E
    LOOP_RESUME_PC = LOOP_COMMAND_PC + 2
    LOOP_ROUTINE = 0x03C0B0DE
    LOOP_ROUTINE_END = 0x03C0B236

    def __init__(self, machine):
        self.machine = machine
        self.code = machine.firmware.data[self.ROUTINE - 0x03A00000:
                                          self.ROUTINE_END - 0x03A00000]
        self.restore_code = machine.firmware.data[0x20B066:0x20B0AC]
        self.loop_code = machine.firmware.data[self.LOOP_ROUTINE - 0x03A00000:
                                               self.LOOP_ROUTINE_END - 0x03A00000]
        self.requested = self.sleeping = False
        self.requests = self.wakes = self.idle_ticks = 0
        self.restores = 0
        self.saved = None
        self.resume_pc = None
        self.hook = machine._code_hook(self._pause, self.RESUME_PC)
        self.loop_hook = machine._code_hook(self._pause, self.LOOP_RESUME_PC)

    def _validate(self):
        if self.machine.read(self.ROUTINE, len(self.code)) != self.code:
            raise Trap('OT715 power-idle original routine/literals changed')

    def request(self):
        cpu = self.machine.cpu
        self._validate()
        if (cpu.reg(15) not in (self.COMMAND_PC, self.LOOP_COMMAND_PC) or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(0) != 2 or cpu.reg(1) != 0x06000800
                or not self.machine.irq.gate_blocked):
            raise Trap('OT715 power-idle command has an unverified native consumer')
        if cpu.reg(15) == self.LOOP_COMMAND_PC:
            if (self.machine.read(self.LOOP_ROUTINE, len(self.loop_code)) != self.loop_code
                    or cpu.reg(4) != 0x060028C0 or cpu.reg(5) != 0x30
                    or cpu.reg(6) != 3 or cpu.reg(7) == 0
                    or self.machine.read(0x03080152, 1) != b'\x30'):
                raise Trap('OT715 power-idle main-loop path has changed code or native prerequisites')
        if self.requested or self.sleeping:
            raise Trap('OT715 power-idle command repeated before wake')
        self.saved = cpu.snapshot()
        self.resume_pc = cpu.reg(15) + 2
        self.requested = True

    def resume_control(self):
        cpu = self.machine.cpu
        self._validate()
        if (self.machine.read(0x03C0B066, len(self.restore_code)) != self.restore_code
                or cpu.reg(15) != self.RESTORE_PC or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(0) != 4 or cpu.reg(1) != 0x06000800
                or self.requested or self.sleeping):
            raise Trap('OT715 power-restore command has an unverified native consumer')
        # The original interrupt-side helper issues 4, delays, releases its
        # nested gate and restores frame control. Retain this command; no DSP
        # running bit, ready flag or callback is implied by it.
        self.restores += 1
        self.machine.trace('power', 'restore_control', restores=self.restores,
                           **self.machine.context())

    def _pause(self, uc, address, size, data):
        if not self.requested:
            return
        self._validate()
        if address != self.resume_pc:
            raise Trap('OT715 power-idle command reached an unexpected successor')
        if (address == self.LOOP_RESUME_PC
                and self.machine.read(self.LOOP_ROUTINE, len(self.loop_code)) != self.loop_code):
            raise Trap('OT715 power-idle main-loop original routine changed before its successor')
        current = self.machine.cpu.snapshot()
        if (current['registers'][:15] != self.saved['registers'][:15]
                or current['cpsr'] != self.saved['cpsr']):
            raise Trap('OT715 power-idle command changed CPU state before its successor')
        # Pause at the following instruction, after the architectural STRH and
        # its MMIO transaction completed. Resume never skips an instruction.
        self.requested = False
        self.sleeping = True
        self.requests += 1
        self.machine.trace('power', 'idle_enter', requests=self.requests,
                           confidence='STRONG INFERENCE command2 idle; wake wiring TENTATIVE',
                           **self.machine.context())
        self.machine.pending = ('idle', 'power_command_2')
        uc.emu_stop()

    def advance(self, ticks):
        if not self.sleeping:
            return
        self.idle_ticks += ticks
        # The original routine deliberately holds the controller gate while
        # asleep. A hardware cause wakes execution; the original C0 read later
        # releases that gate before ordinary CPU exception delivery is allowed.
        pending = self.machine.irq.irq_pending | self.machine.irq.fiq_pending
        if pending:
            self.sleeping = False
            self.wakes += 1
            self.machine.trace('power', 'idle_wake', sources=pending, wakes=self.wakes,
                               **self.machine.context())


    def snapshot(self):
        return dict(requested=self.requested, sleeping=self.sleeping,
                    requests=self.requests, wakes=self.wakes, idle_ticks=self.idle_ticks,
                    restores=self.restores,
                    resume_pc=self.resume_pc,
                    limitation='command2 idle / native command4 restore; physical clock/power effects UNKNOWN')

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
        if self.loop_hook is not None:
            self.machine.uc.hook_del(self.loop_hook)
            self.loop_hook = None
