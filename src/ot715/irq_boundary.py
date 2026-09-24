"""Finish a native outermost gate load before OT-715 IRQ arbitration.

Unicorn aborts an MMIO load when its callback stops execution. Defer before
reading the device, then replay the unchanged single load outside that callback.
No device transaction is repeated and no ARM instruction is implemented here.
"""
from unicorn import UcError
from phoneemu.errors import Trap


class IRQBoundary:
    RELEASE = 0x060028C0

    def __init__(self, machine):
        self.machine = machine
        self.running = self.replaying = False
        self.transaction = None
        self.replay_reads = 0
        self.requested = self.completed = 0

    def _eligible(self):
        irq, cpu = self.machine.irq, self.machine.cpu
        return bool((irq.fiq_pending and not cpu.cpsr & 0x40)
                    or (irq.irq_pending and not cpu.cpsr & 0x80))

    def before_read(self, address, width):
        if not self.running:
            return False
        if self.replaying:
            expected = self.transaction
            if (expected is None or address != self.RELEASE or width != 2
                    or self.machine.cpu.reg(15) != expected['pc']
                    or self.replay_reads):
                raise Trap('OT715 IRQ gate replay issued an unexpected MMIO read')
            self.replay_reads += 1
            return False
        if (address != self.RELEASE or self.machine.irq.gate_depth != 1
                or not self._eligible()):
            return False
        if self.transaction is not None:
            raise Trap('OT715 IRQ gate load already awaits completion')
        cpu = self.machine.cpu
        pc, thumb = cpu.reg(15), bool(cpu.cpsr & 0x20)
        size = 2 if thumb else 4
        code = self.machine.read(pc, size)
        opcode = int.from_bytes(code, 'little')
        # Every confirmed consumer is an aligned, unsigned LDRH with immediate
        # offset zero and no writeback. Restrict replay to this single-access
        # form; multi-load and PC-target forms cannot be assumed restartable.
        if thumb:
            valid = opcode & 0xFFC0 == 0x8800
            rn, rd = (opcode >> 3) & 7, opcode & 7
        else:
            valid = opcode & 0xFFF00FFF == 0xE1D000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
        if width != 2 or not valid or cpu.reg(rn) != self.RELEASE:
            raise Trap(f'OT715 IRQ gate boundary unsupported native load at {pc:#010x}')
        self.transaction = dict(pc=pc, size=size, code=code, rd=rd, cpu=cpu.snapshot())
        self.requested += 1
        self.machine.pending = ('irq_gate', 'outermost_gate_release')
        self.machine.uc.emu_stop()
        return True

    def finish(self):
        expected = self.transaction
        if expected is None or self.replaying:
            raise Trap('OT715 IRQ gate replay has no deferred load')
        cpu = self.machine.cpu
        if (cpu.snapshot() != expected['cpu']
                or self.machine.read(expected['pc'], expected['size']) != expected['code']
                or self.machine.irq.gate_depth != 1):
            raise Trap('OT715 IRQ gate load changed before native replay')
        self.machine.pending = None
        previous_running = self.running
        self.running = self.replaying = True
        self.replay_reads = 0
        try:
            cpu.run(1)
        except UcError as error:
            raise Trap(f'OT715 IRQ gate native replay failed: {error}; {cpu.snapshot()}') from error
        finally:
            self.running, self.replaying = previous_running, False
        if self.machine.pending is not None:
            raise Trap(f'OT715 IRQ gate replay stopped unexpectedly: {self.machine.pending}')
        after = cpu.snapshot()
        registers = expected['cpu']['registers'][:]
        registers[expected['rd']] = 0  # The one actual device read decrements 1 to 0.
        registers[15] = expected['pc'] + expected['size']
        if (self.replay_reads != 1 or self.machine.irq.gate_depth != 0
                or after != dict(registers=registers, cpsr=expected['cpu']['cpsr'])):
            raise Trap('OT715 IRQ gate native replay did not complete its single load')
        self.transaction = None
        self.completed += 1
        self.machine.trace('irq', 'gate_load_committed', load_pc=expected['pc'],
                           completed=self.completed, **self.machine.context())

    def snapshot(self):
        return dict(requested=self.requested, completed=self.completed,
                    pending_pc=None if self.transaction is None else self.transaction['pc'],
                    limitation='verified non-writeback LDRH only; quantized interrupt latency')
