"""Opt-in UDP transport at the OT756 Openwave WDP platform interface."""

from argparse import Namespace
from collections import deque
from time import monotonic
from uuid import uuid4

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu import wap_gateway
from phoneemu.wap_gateway import DEFAULT_GATEWAY as LOOPBACK_RECEIVER, load_gateway_preferences
from phoneemu.wap_udp import (MAX_DATAGRAM, DatagramTransport, add_arguments,
                              connect_udp as _connect_udp, enabled, endpoint, replay_events)
from .flash import replace_storage_file


STATUS = 0x03E7BA88
OPEN = 0x03E7BC58
CLOSE = 0x03E7BCDA
SEND = 0x03E7BAEE
PULL = 0x03E7BB6C
PUMP = 0x03E6E424
WAP_RECEIVE = 0x03F21D30
WAP_RECEIVE_RETURN = 0x03E82C93
RECEIVE_POLL_EPOCHS = 12
READY = 0x03EE9BB4
LINK_ERROR = 0x03EE9BBC
CURRENT_TASK = 0x2D30
WAP_TASK_ENTRY = 0x03E82DDD
CALLER_SAVED = (0, 1, 2, 3, 12, 14)

CALLERS = {
    STATUS: 0x03F4B1C1, OPEN: 0x03F12459, SEND: 0x03F1177F,
    PULL: 0x03ED52B9, CLOSE: 0x03F12409,
}


def gateway_preference_path():
    return wap_gateway.gateway_preference_path('alcatel-ot756')


def save_gateway_preferences(path, gateway, allow_nonloopback):
    wap_gateway.save_gateway_preferences(path, gateway, allow_nonloopback, replace=replace_storage_file)


def _probe_uintvar(payload, offset):
    value = 0
    for end, octet in enumerate(payload[offset:offset + 5], offset + 1):
        value = (value << 7) | (octet & 0x7f)
        if not octet & 0x80:
            if value <= 0xffffffff:
                return value, end
            break
    raise ValueError('Gateway returned an invalid WSP ConnectReply.')


def _probe_session(payload):
    """Return the wire session ID after checking the ConnectReply lengths."""
    _, session_end = _probe_uintvar(payload, 1)
    capabilities, offset = _probe_uintvar(payload, session_end)
    headers, offset = _probe_uintvar(payload, offset)
    if offset + capabilities + headers != len(payload):
        raise ValueError('Gateway returned an invalid WSP ConnectReply.')
    return payload[1:session_end]


class GatewayProbe:
    """One WSP Connect on an independent UDP socket with no origin request."""

    def __init__(self, address, *, timeout=3):
        self.socket = _connect_udp(address)
        try:
            # Complete class-2 Invoke, fresh TID 1, WSP 1.3 and empty caps/headers.
            self.socket.send(bytes.fromhex('0e 00 01 22 01 13 00 00'))
        except BaseException:
            self.close()
            raise
        self.deadline = monotonic() + timeout

    def poll(self):
        if monotonic() >= self.deadline:
            raise TimeoutError('No WSP ConnectReply within the probe timeout.')
        for _ in range(8):
            try:
                reply = self.socket.recv(65535)
            except BlockingIOError:
                return None
            if len(reply) < 3 or reply[1:3] != b'\x80\x01':
                raise ValueError('Gateway returned an unexpected UDP reply.')
            if reply[0] in (0x18, 0x19) and len(reply) == 3:
                continue  # An Invoke acknowledgment can precede the Result.
            if reply[0] & ~0x05 != 0x12 or reply[3:4] != b'\x02':
                raise ValueError('Gateway did not return a complete WSP ConnectReply.')
            session = _probe_session(reply[3:])
            # Acknowledge the Result, then release the probe's WSP session.
            try:
                self.socket.send(b'\x18\x00\x01')
                self.socket.send(b'\x0e\x00\x02\x00\x05' + session)
            except OSError:
                return 'Got WAP ConnectReply. Session cleanup send failed.'
            return 'Gateway replied to WAP Connect.'
        return None

    def close(self):
        self.socket.close()


def receive_task(machine, task):
    pool, count, stride = (machine.u32(address) for address in (0x660, 0x664, 0x668))
    if (pool, count, stride) != (0x1A3C, 50, 0x40):
        return False
    if not pool <= task < pool + count * stride or (task - pool) % stride:
        return False
    stack = machine.u32(task + 0x18)
    return 0x03000000 <= stack < 0x03400000 and machine.u32(stack) == WAP_TASK_ENTRY


class WapUdp(DatagramTransport):
    @classmethod
    def open_window_transport(cls, machine, gateway, allow_nonloopback):
        args = Namespace(wap_udp_adapter=gateway, allow_nonloopback=allow_nonloopback,
                         wap_udp_replay=None,
                         wap_udp_trace=machine.output / f'wap-udp-{uuid4().hex}.jsonl')
        transport = cls(args, machine.output)
        try:
            transport.attach(machine)
        except BaseException:
            transport.close()
            raise
        return transport

    def __init__(self, args, output):
        super().__init__(args, output)
        self.machine = None
        self.hooks = []
        self.ingress = deque()
        self.route = None
        self.callback = None
        self.receive_poll_until = 0

    def set_live_enabled(self, enabled):
        if enabled and self.socket is None:
            self.socket = _connect_udp(self.address)
        elif not enabled and self.socket is not None:
            self.socket.close()
            self.socket = None
            self.receive_poll_until = 0
            if self.route is not None:
                # Notify the same native recipient that it lost its bearer.
                # A reply already being copied can complete on its own stack.
                self.ingress.clear()
                self.ingress.append((self.route, None))
                self.route = None

    def set_gateway(self, address, *, persist=None):
        """Prepare the replacement before saving and switching a live socket."""
        replacement = _connect_udp(address) if self.socket is not None and address != self.address else None
        try:
            if persist is not None:
                persist()
        except BaseException:
            if replacement is not None:
                replacement.close()
            raise
        if replacement is not None:
            self.set_live_enabled(False)
            self.socket = replacement
        self.address = address

    def attach(self, machine):
        if self.machine is not None or machine._wap_udp is not None:
            raise ValueError('A WAP UDP adapter is already attached')
        self.machine = machine
        machine._wap_udp = self
        self.start_replay(machine.quanta)
        try:
            for address in (*CALLERS, PUMP, WAP_RECEIVE):
                self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self.instruction,
                                                      begin=address, end=address))
        except BaseException:
            self.detach()
            raise

    def detach(self):
        if self.machine is not None:
            self.machine._wap_udp = None
            for hook in self.hooks:
                self.machine.uc.hook_del(hook)
            self.machine = None
        self.hooks.clear()
        self.ingress.clear()
        self.route = self.callback = None
        self.receive_poll_until = 0

    def close(self):
        self.detach()
        self.close_host()

    def accept(self, data):
        self.record_ingress(self.machine.quanta, data)
        if self.route is not None:
            self.ingress.append((self.route, data))

    def advance(self):
        self.poll(self.machine.quanta, self.accept)

    def send(self, data):
        return self.send_at(self.machine.quanta, data)

    def instruction(self, _uc, pc, size, _data):
        machine = self.machine
        cpu = machine.cpu
        if machine.pending is not None or size != 2 or not cpu.cpsr & 0x20:
            return
        if pc == PUMP:
            self.pump()
            return
        if pc == WAP_RECEIVE:
            if self.callback is not None:
                self.pump(pc)
            elif cpu.reg(14) == WAP_RECEIVE_RETURN and receive_task(machine, machine.u32(CURRENT_TASK)):
                if self.ingress:
                    self.pump(pc)
                elif machine.quanta < self.receive_poll_until:
                    # Give the host socket a bounded poll window before the
                    # native WAP thread blocks on its platform mailbox.
                    _uc.emu_stop()
            return
        expected = CALLERS[pc]
        if cpu.reg(14) != expected or cpu.reg(0) != 0:
            return
        r1, r2 = cpu.reg(1), cpu.reg(2)
        if pc == PULL:
            if self.callback is not None and machine.u32(CURRENT_TASK) == self.callback[2]:
                cpu.return_call(self.pull(r1, r2, cpu.reg(3), cpu.reg(13)))
            return
        if r1 != 0 or self.socket is None and self.replay is None:
            return
        if pc == STATUS:
            cpu.return_call(3)
        elif pc == OPEN:
            cpu.return_call()
        elif pc == CLOSE:
            self.route = None
            self.ingress.clear()
            self.receive_poll_until = 0
            cpu.return_call()
        elif pc == SEND:
            sp = cpu.reg(13)
            pointer, length = machine.u32(sp), machine.u32(sp + 4)
            peer = machine.read(cpu.reg(3), 8)
            if length > MAX_DATAGRAM or peer[0] != 4:
                cpu.return_call(-1)
                return
            # Use the guest peer for WDP demultiplexing. Only the host socket
            # interprets the separately configured host IP and UDP port.
            self.route = r2, r1, peer
            result = self.send(machine.read(pointer, length))
            if result == 0:
                self.receive_poll_until = machine.quanta + RECEIVE_POLL_EPOCHS
            cpu.return_call(result)

    def pump(self, site=PUMP):
        machine = self.machine
        cpu = machine.cpu
        task = machine.u32(CURRENT_TASK)
        if self.callback is not None:
            frame, sp, owner, _route, _data, return_site = self.callback
            regs, cpsr = frame
            if (site != return_site or sp != cpu.reg(13) or owner != task
                    or cpu.cpsr & 0x1f != cpsr & 0x1f):
                return
            self.callback = None
            machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
            for register, value in zip(CALLER_SAVED, regs):
                cpu.set_reg(register, value)
            if site == PUMP:
                return
        # The GUI can send through WDP too. The platform delivers socket
        # indications in the WAP task, regardless of the sender's task.
        if not self.ingress or not receive_task(machine, task):
            return
        route, data = self.ingress.popleft()
        port, selector, _peer = route
        frame = tuple(cpu.reg(register) for register in CALLER_SAVED), cpu.cpsr
        self.callback = frame, cpu.reg(13), task, route, data, site
        self.counts['indicated'] += 1
        cpu.set_reg(0, 0)
        # The platform already translates the context when calling this seam.
        # At 03E6E64A–52 R1 gets the selector and R2 the original local port.
        cpu.set_reg(1, selector)
        cpu.set_reg(2, port)
        cpu.set_reg(14, site | 1)
        cpu.branch((LINK_ERROR if data is None else READY) | 1)

    def pull(self, selector, port, peer_out, sp):
        machine = self.machine
        frame, saved_sp, task, route, data, site = self.callback
        packet_port, packet_selector, peer = route
        if data is None or (port, selector) != (packet_port, packet_selector):
            return -1
        length_out = machine.u32(sp + 4)
        capacity = machine.u32(length_out)
        if len(data) > capacity:
            return -1
        machine.write(peer_out, b'\x04\x00' + peer[2:])
        if data:
            machine.write(machine.u32(sp), data)
        machine.write(length_out, len(data).to_bytes(4, 'little'))
        self.callback = frame, saved_sp, task, route, None, site
        self.counts['pulled'] += 1
        return 0
