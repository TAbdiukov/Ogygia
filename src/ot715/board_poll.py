"""Let independent board clocks progress at two original shutdown waits."""
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from .serial import SerialFIFO
from .timers import Timers


class BoardPollWait:
    COUNTER_PC = 0x03CF1060
    SERIAL_PC = 0x03C1BBE6
    SERIAL_CONTEXT = 0x03080870
    CODE_RANGES = {COUNTER_PC: (0x03CF105E, 0x03CF107E),
                   SERIAL_PC: (0x03C1BBD2, 0x03C1BBF0)}
    POLL_SITES = {Timers.TIMEBASE: COUNTER_PC, SerialFIFO.BASE + 4: SERIAL_PC}

    def __init__(self, machine):
        self.machine = machine
        image = machine.firmware
        self.code = {}
        if len(image.data) == EXPECTED_SIZE and image.sha256 == EXPECTED_SHA256:
            self.code = {pc: (start, image.data[start - 0x03A00000:end - 0x03A00000])
                         for pc, (start, end) in self.CODE_RANGES.items()}
        self.active = False
        self.proof = None
        self.gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, self._committed)

    def begin_slice(self, *, elapsed):
        self.active = elapsed and bool(self.code)

    def _blocked(self):
        frame = self.machine.frame_timer
        return (frame.enabled and frame.frame_pending
                and (frame.ticks + 1) % frame.frame_ticks == 0)

    def _waiting(self, pc, value):
        machine = self.machine
        start, code = self.code[pc]
        if machine.read(start, len(code)) != code:
            return False
        reg = machine.cpu.reg
        if pc == self.COUNTER_PC:
            # The original second LDRH must agree with the first one. The
            # native branches compare the stable sample against both bounds.
            initial, target = reg(1), reg(3)
            if (reg(4) != Timers.TIMEBASE or reg(0) != value
                    or value != machine.timers.counter & 0xFFFF
                    or initial > 0xFFFF or target > 0xFFFF or initial == target):
                return False
            if initial < target:
                return initial <= value <= target
            return value <= target or value >= initial

        # The original receives expect as many bytes as the in-flight
        # transaction. The software timeout and active descriptor are live.
        serial = machine.serial
        return (value == 0 and reg(1) == SerialFIFO.BASE and reg(5) == self.SERIAL_CONTEXT
                and serial.control == 1 and serial.in_flight is not None
                and not serial.rx and not serial.tx
                and serial.due == serial.ticks + SerialFIFO.TRANSFER_TICKS
                and reg(2) == len(serial.in_flight)
                and machine.u32(self.SERIAL_CONTEXT + 0x20) == reg(4)
                and 1 < machine.u32(self.SERIAL_CONTEXT + 0x24) <= 0x8000)

    def observe(self, address, width, value):
        if not self.active or width != 2 or (pc := self.POLL_SITES.get(address)) is None:
            return
        machine = self.machine
        cpu = machine.cpu
        if (self._blocked() and cpu.reg(15) == pc and cpu.cpsr & 0x3F == 0x33
                and self._waiting(pc, value)):
            self.proof = (pc, value, cpu.cpsr, machine.frame_timer.ticks)
            self.gate.arm()

    def _complete(self, address):
        proof, self.proof = self.proof, None
        self.gate.disarm()
        if proof is None:
            return False
        pc, value, cpsr, ticks = proof
        machine = self.machine
        cpu = machine.cpu
        destination = 2 if pc == self.COUNTER_PC else 3
        if (machine.pending is not None or address != pc + 2 or cpu.reg(15) != address
                or cpu.cpsr != cpsr or cpu.reg(destination) != value
                or machine.frame_timer.ticks != ticks or not self._blocked()
                or not self._waiting(pc, value)):
            return False
        machine.pending = ('device_wait', dict(source='board_poll', poll_pc=pc,
                                              frame_tick=ticks))
        return True

    def _committed(self, uc, address, size, data):
        if size == 2 and self._complete(address):
            uc.emu_stop()

    def finish_cpu(self):
        # A CPU budget may end on the LDRH itself, before its successor hook.
        if self.proof is not None:
            self._complete(self.machine.cpu.reg(15))
        self.active = False

    def close(self):
        self.gate.close()
