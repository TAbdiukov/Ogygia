"""Virtual CSD datagrams at the V309 WAP worker's native PPP message boundary."""

from collections import deque
from struct import Struct

from unicorn import UC_HOOK_CODE, UcError

from phoneemu.wap_udp import DatagramTransport, MAX_DATAGRAM, WAP_UDP_PORT
from .dialup_audio import DialupAudio
from .models.lg_w5200.machine import W5200_V309_SHA256
from .trace import Trap


SEND = 0x296D8
WAP, PPP, UI = 75, 57, 64
START, SEND_DATAGRAM, RECEIVE_DONE, STOP = 0x4905, 0x4903, 0x4902, 0x4907
START_REPLY, SEND_REPLY, RECEIVE, STOP_REPLY = 0x4906, 0x4904, 0x4901, 0x4908
BROWSER_CLOSED = 0x4701
CALLS = {0x282AC5: (PPP, START, 108), 0x281EB5: (PPP, SEND_DATAGRAM, 24),
         0x27E9B9: (PPP, RECEIVE_DONE, 4), 0x282E49: (PPP, STOP, 1),
         0x27F193: (UI, BROWSER_CLOSED, 1)}
DATAGRAM = Struct('<4s4s5H2xI')
MAX_RECEIVE = 4096
MAX_INGRESS = 64


def supported(machine):
    return (machine.firmware.sha256 == W5200_V309_SHA256 and machine.code_base == 0x00FFFFF8
            and machine.network.enabled)


class WapUdp(DatagramTransport):
    def __init__(self, args, output):
        super().__init__(args, output)
        self.machine = None
        self.hook = None
        self.bound = False
        self.retiring = False
        self.route = None
        self.awaiting_release = False
        self.ingress = deque()
        self.dialup_monitor = None

    def attach(self, machine):
        if not supported(machine):
            raise ValueError('LG W5200 WAP requires the verified V309 image and local registration.')
        if self.machine is not None or machine._wap_udp is not None:
            raise ValueError('A WAP UDP adapter is already attached.')
        pc = machine.code_base + SEND
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self.instruction, begin=pc, end=pc)
        self.machine = machine
        machine._wap_udp = self
        self.start_replay(machine.quanta)

    def close(self):
        self.set_dialup_monitor(False)
        if self.machine is not None:
            self.machine.uc.hook_del(self.hook)
            self.machine._wap_udp = None
            self.machine = self.hook = None
        self.ingress.clear()
        self.close_host()

    def set_dialup_monitor(self, enabled):
        if enabled and self.dialup_monitor is None:
            self.dialup_monitor = DialupAudio(self.machine.audio)
        elif not enabled and self.dialup_monitor is not None:
            self.dialup_monitor.stop()
            self.dialup_monitor = None

    def replace_live_socket(self, replacement):
        if self.socket is not None:
            self.socket.close()
        self.socket = replacement
        self.retire_bearer()

    def retire_bearer(self):
        self.ingress.clear()
        self.route = None
        if self.bound and not self.retiring:
            self.retiring = True
            self.machine.network.queue_wap(STOP_REPLY, bytes(1))
            if self.dialup_monitor is not None:
                self.dialup_monitor.stop()

    def reset_bearer(self):
        if self.bound and not self.retiring and self.dialup_monitor is not None:
            self.dialup_monitor.stop()
        self.ingress.clear()
        self.route = None
        self.bound = self.retiring = False

    def advance(self):
        m = self.machine
        if self.bound and not self.retiring and not m.network._ready():
            self.retire_bearer()
        self.poll(m.quanta, self.accept)
        if self.ingress and not self.awaiting_release and len(m.network.pending) < 30:
            data = self.ingress.popleft()
            local, remote, local_port, remote_port = self.route
            payload = DATAGRAM.pack(remote, local, remote_port, local_port, len(data), 0, len(data), 0)
            m.network.queue_wap(RECEIVE, payload, datagram=data)
            self.awaiting_release = True
            self.counts['indicated'] += 1
            if self.dialup_monitor is not None:
                self.dialup_monitor.receive(data)

    def accept(self, data):
        self.record_ingress(self.machine.quanta, data)
        if data is None:
            self.retire_bearer()
        elif self.route and 0 < len(data) <= MAX_RECEIVE and len(self.ingress) < MAX_INGRESS:
            self.ingress.append(data)

    def instruction(self, uc, _pc, size, _data):
        m, cpu = self.machine, self.machine.cpu
        if size != 2 or m.pending is not None or cpu.reg(0) not in (PPP, UI):
            return
        call = CALLS.get(cpu.reg(14) - m.code_base)
        if call is None or not cpu.cpsr & 0x20 or m.native.current_id() != WAP:
            return
        destination, event, length = call
        if cpu.reg(0) != destination:
            return
        try:
            envelope = cpu.reg(1)
            descriptor = m.u32(envelope)
            info = m.native.message_info(descriptor - 10)
            if (not info or info['source'] != WAP or info['event'] != event
                    or info['payload_length'] != length or m.u32(envelope+4) != descriptor+2):
                raise Trap(f'W5200 WAP message {event:#06x} does not match the V309 ABI')
            if event == BROWSER_CLOSED:
                # The browser can exit without sending a PPP stop.
                self.reset_bearer()
                return
            payload = m.read(descriptor+2, length)
            if not self.consume(event, payload):
                return
            cpu.set_reg(0, envelope)
            cpu.branch((m.code_base + m.network.FREE) | 1)
        except (Trap, UcError) as error:
            m.pending = ('trap', str(error))
            uc.emu_stop()

    def consume(self, event, payload):
        network = self.machine.network
        if event == START:
            if (payload[0] != 0 or not network.registered or not network._ready()
                    or (self.socket is None and self.replay is None)):
                return False
            self.reset_bearer()
            self.bound = True
            network.queue_wap(START_REPLY, bytes(108))
            if self.dialup_monitor is not None:
                self.dialup_monitor.connect()
            return True
        if event == RECEIVE_DONE and self.awaiting_release:
            self.awaiting_release = False
            self.counts['pulled'] += 1
            return True
        if not self.bound:
            return False
        if event == STOP:
            self.reset_bearer()
            network.queue_wap(STOP_REPLY, bytes(1))
        elif event == SEND_DATAGRAM:
            self.transmit(payload)
        else:
            return False
        return True

    def transmit(self, payload):
        m = self.machine
        local, remote, local_port, remote_port, length, offset, total, pointer = DATAGRAM.unpack(payload)
        ram = m.config['memory']
        if (offset+length > total
                or not ram['ram_base'] <= pointer <= ram['ram_base']+ram['ram_size']-total):
            raise Trap(f'Invalid W5200 WAP UDP buffer {pointer:#010x}, length {length}, offset {offset}')
        result = 3  # The original PPP task uses 3 when the bearer cannot send.
        if not self.retiring and local_port and remote_port == WAP_UDP_PORT and 0 < length <= MAX_DATAGRAM:
            route = (local, remote, local_port, remote_port)
            if self.route != route:
                self.ingress.clear()
                self.route = route
            data = m.read(pointer+offset, length)
            if self.send_at(m.quanta, data) == 0:
                result = 0
                if self.dialup_monitor is not None:
                    self.dialup_monitor.transmit(data)
        m.network.queue_wap(SEND_REPLY, payload[8:12] + bytes([result, 0, 0, 0]), release=pointer)

    def snapshot(self):
        return dict(enabled=self.socket is not None or self.replay is not None,
                    bound=self.bound, retiring=self.retiring, pending=len(self.ingress),
                    awaiting_release=self.awaiting_release, counts=dict(self.counts))
