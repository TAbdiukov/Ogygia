"""Opt-in host datagrams at the KK188451 WDP platform interface."""

from collections import deque
from dataclasses import dataclass

from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.wap_udp import DatagramTransport, MAX_DATAGRAM


FIRMWARE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
STATUS = 0x03E62164
OPEN = 0x03E622F2
CLOSE = 0x03E6232C
SEND = 0x03E621BC
PULL = 0x03E6221E
PUMP = 0x03E6A864
READY = 0x03E5ACF6
NOTIFY_STATUS = 0x03E7A9AC
CURRENT_TASK = 0x25D4
WAP_TASK_ENTRY = 0x03E6A993
BEARER_TABLE = 0x030BEBCC
CALLERS = {STATUS: 0x03EB616D, OPEN: 0x03EB607B, CLOSE: 0x03EB60A7,
           SEND: 0x03EB614D, PULL: 0x03EB5E77}
CALLER_SAVED = (0, 1, 2, 3, 12, 14)


def guest_ram(address, size):
    return 0x03000000 <= address <= 0x03200000 - size


@dataclass
class Indication:
    registers: tuple
    cpsr: int
    sp: int
    task: int
    route: tuple | None
    data: bytes | None


class WapUdp(DatagramTransport):
    def __init__(self, args, output):
        super().__init__(args, output)
        self.machine = None
        self.hooks = []
        self.ingress = deque()
        self.binding = None
        self.route = None
        self.callback = None
        self.status_pending = False

    def attach(self, machine):
        if machine.firmware.sha256 != FIRMWARE_SHA256:
            raise ValueError('OT-715 WAP UDP requires the verified KK188451 firmware')
        if self.machine is not None or machine._wap_udp is not None:
            raise ValueError('A WAP UDP adapter is already attached')
        self.machine = machine
        machine._wap_udp = self
        self.start_replay(machine.quanta)
        try:
            for address in (*CALLERS, PUMP):
                self.hooks.append(machine._code_hook(self.instruction, address))
        except BaseException:
            self.detach()
            raise

    def detach(self):
        if self.machine is not None:
            for hook in self.hooks:
                self.machine.uc.hook_del(hook)
            self.machine._wap_udp = None
            self.machine = None
        self.hooks.clear()
        self.ingress.clear()
        self.binding = self.route = self.callback = None
        self.status_pending = False

    def close(self):
        self.detach()
        self.close_host()

    def replace_live_socket(self, replacement):
        """Retire the old virtual bearer at the next WAP worker opportunity."""
        if self.socket is not None:
            self.socket.close()
        self.socket = replacement
        self.status_pending |= self.binding is not None
        self.binding = self.route = None
        self.ingress.clear()

    def accept(self, data):
        self.record_ingress(self.machine.quanta, data)
        if self.route is not None and len(self.ingress) < 64:
            self.ingress.append((self.route, data))

    def advance(self):
        self.poll(self.machine.quanta, self.accept)

    def wap_task(self):
        m = self.machine
        task = m.u32(CURRENT_TASK)
        sp = m.cpu.reg(13)
        for record in m.tasks:
            if record['tcb'] == task and record['entry'] == WAP_TASK_ENTRY:
                base = record['stack_base']
                if base + 1024 <= sp <= base + record['stack_size']:
                    return task
        return None

    def instruction(self, _uc, pc, size, _data):
        m, cpu = self.machine, self.machine.cpu
        if m.pending is not None or size != 2 or cpu.cpsr & 0x3f != 0x33:
            return
        if pc == PUMP:
            self.pump()
            return
        if cpu.reg(14) != CALLERS[pc]:
            return
        index, port, r2, r3 = (cpu.reg(register) for register in range(4))
        # Native enumeration uses eight-byte rows with bearer and backend
        # bytes at +4/+5. The GPRS row is conditional on the active profile.
        if index >= 3 or m.read(BEARER_TABLE + index * 8 + 4, 2) != b'\x01\x00':
            return
        if pc == STATUS:
            if guest_ram(r2, 4) and guest_ram(r3, 4):
                available = self.socket is not None or self.replay is not None
                m.write(r2, int(available).to_bytes(4, 'little'))
                ready = self.binding is not None and self.binding[0] == index
                m.write(r3, int(ready).to_bytes(4, 'little'))
                cpu.return_call()
        elif pc == OPEN:
            if ((self.socket is not None or self.replay is not None)
                    and self.wap_task() is not None and 0 < port <= 0xffff):
                if self.binding == (index, port):
                    cpu.return_call()
                    return
                self.ingress.clear()
                self.binding, self.route = (index, port), None
                # The original enqueue routine returns to the WDP open caller.
                cpu.set_reg(0, 0x11)
                cpu.set_reg(1, 0)
                cpu.branch(NOTIFY_STATUS | 1)
        elif pc == CLOSE:
            if self.binding is not None and self.binding[0] == index:
                self.binding = self.route = None
                self.ingress.clear()
            # The class-1 firmware close clears its native request byte.
        elif pc == SEND:
            if self.binding == (index, port):
                cpu.return_call(self.send(index, port, r2, r3, cpu.reg(13)))
        elif self.callback is not None and m.u32(CURRENT_TASK) == self.callback.task:
            cpu.return_call(self.pull(index, port, r2, r3, cpu.reg(13)))

    def send(self, index, port, peer_pointer, payload, sp):
        m = self.machine
        if not guest_ram(sp, 4):
            return -1
        length = m.u32(sp)
        if (not 0 < length <= MAX_DATAGRAM or not guest_ram(payload, length)
                or not guest_ram(peer_pointer, 29)):
            return -1
        peer = m.read(peer_pointer, 29)
        if peer[:2] != b'\x04\x00':
            return -1
        route = (index, port, peer)
        if self.route != route:
            self.ingress.clear()
        self.route = route
        return self.send_at(m.quanta, m.read(payload, length))

    def pump(self):
        m, cpu = self.machine, self.machine.cpu
        if self.callback is not None:
            callback = self.callback
            if callback.sp == cpu.reg(13) and callback.task == m.u32(CURRENT_TASK):
                self.callback = None
                m.uc.reg_write(UC_ARM_REG_CPSR, callback.cpsr)
                for register, value in zip(CALLER_SAVED, callback.registers):
                    cpu.set_reg(register, value)
            return
        if (not self.status_pending and not self.ingress) or (task := self.wap_task()) is None:
            return
        if self.status_pending:
            route, data = None, None
            self.status_pending = False
        else:
            route, data = self.ingress.popleft()
        self.callback = Indication(tuple(cpu.reg(register) for register in CALLER_SAVED),
                                   cpu.cpsr, cpu.reg(13), task, route, data)
        cpu.set_reg(14, PUMP | 1)
        if data is None:
            if route is not None:
                self.binding = self.route = None
                self.ingress.clear()
            cpu.set_reg(0, 0x11)
            cpu.set_reg(1, 0)
            cpu.branch(NOTIFY_STATUS | 1)
        else:
            index, port, _peer = route
            self.counts['indicated'] += 1
            cpu.set_reg(0, index)
            cpu.set_reg(1, port)
            cpu.branch(READY | 1)

    def pull(self, index, port, peer_out, destination, sp):
        m, callback = self.machine, self.callback
        if not guest_ram(sp, 4):
            return -1
        length_out = m.u32(sp)
        if not guest_ram(length_out, 4):
            return -1
        data = callback.data
        if (data is None or callback.route[:2] != (index, port) or not guest_ram(peer_out, 29)
                or not guest_ram(destination, len(data)) or len(data) > m.u32(length_out)):
            # Openwave tests the output length after the provider returns.
            # The original data provider also zeros it on a receive failure.
            m.write(length_out, bytes(4))
            return -1
        m.write(peer_out, callback.route[2][:8] + b'\xff' * 21)
        if data:
            m.write(destination, data)
        m.write(length_out, len(data).to_bytes(4, 'little'))
        callback.data = None
        self.counts['pulled'] += 1
        return 0
