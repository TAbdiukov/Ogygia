"""Opt-in UDP transport at the OT756 Openwave WDP platform interface."""

from argparse import Namespace
from collections import deque
from ipaddress import ip_address
import json
import os
from pathlib import Path
import socket
from tempfile import NamedTemporaryFile
from time import monotonic
from uuid import uuid4

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.artifacts import user_data_root
from .flash import replace_storage_file


STATUS = 0x03E7BA88
OPEN = 0x03E7BC58
CLOSE = 0x03E7BCDA
SEND = 0x03E7BAEE
PULL = 0x03E7BB6C
PUMP = 0x03E6E424
READY = 0x03EE9BB4
LINK_ERROR = 0x03EE9BBC
CURRENT_TASK = 0x2D30
WAP_TASK_ENTRY = 0x03E82DDD
MAX_DATAGRAM = 65507
LOOPBACK_RECEIVER = '127.0.0.1:9201'
CALLER_SAVED = (0, 1, 2, 3, 12, 14)

CALLERS = {
    STATUS: 0x03F4B1C1, OPEN: 0x03F12459, SEND: 0x03F1177F,
    PULL: 0x03ED52B9, CLOSE: 0x03F12409,
}


def add_arguments(parser):
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--wap-udp-adapter', metavar='IP:PORT',
                      help='Override the saved WAP UDP gateway (headless runs connect at startup)')
    mode.add_argument('--wap-udp-replay', type=Path, metavar='JSONL',
                      help='Replay captured WDP ingress by absolute epoch without a socket')
    parser.add_argument('--wap-udp-trace', type=Path, metavar='JSONL',
                        help='New trace file (default: wap-udp.jsonl under the output directory)')
    parser.add_argument('--allow-nonloopback', action='store_true',
                        help='Allow an explicitly selected non-loopback WAP UDP endpoint')


def enabled(args):
    configured = args.wap_udp_adapter is not None or args.wap_udp_replay is not None
    if not configured and (args.wap_udp_trace is not None or args.allow_nonloopback):
        raise ValueError('WAP UDP options require --wap-udp-adapter or --wap-udp-replay')
    return configured


def endpoint(value, allow_nonloopback=False, *,
             nonloopback_error='WAP UDP endpoint outside loopback requires --allow-nonloopback'):
    host, separator, port = value.rpartition(':')
    if host.startswith('[') and host.endswith(']'):
        host = host[1:-1]
    if not separator or not port.isascii() or not port.isdecimal() or '%' in host:
        raise ValueError('WAP UDP endpoint requires a literal IP address and numeric port')
    address = ip_address(host)
    number = int(port)
    if not 1 <= number <= 65535:
        raise ValueError('WAP UDP port must be 1 through 65535')
    mapped = getattr(address, 'ipv4_mapped', None)
    if not allow_nonloopback and not (mapped or address).is_loopback:
        raise ValueError(nonloopback_error)
    return (socket.AF_INET if address.version == 4 else socket.AF_INET6), (str(address), number)


def gateway_preference_path():
    return user_data_root() / 'alcatel-ot756' / 'wap-gateway.json'


def load_gateway_preferences(path):
    try:
        settings = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
        return LOOPBACK_RECEIVER, False
    if (not isinstance(settings, dict) or not isinstance(settings.get('gateway'), str)
            or type(settings.get('allow_nonloopback')) is not bool):
        raise ValueError('Invalid WAP gateway preferences')
    gateway, allow_nonloopback = settings['gateway'], settings['allow_nonloopback']
    endpoint(gateway, allow_nonloopback)
    return gateway, allow_nonloopback


def save_gateway_preferences(path, gateway, allow_nonloopback):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent,
                                prefix=path.name + '.', suffix='.tmp', delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(dict(gateway=gateway, allow_nonloopback=allow_nonloopback), stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        replace_storage_file(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _connect_udp(address):
    family, destination = address
    connection = socket.socket(family, socket.SOCK_DGRAM)
    try:
        connection.setblocking(False)
        connection.connect(destination)
    except BaseException:
        connection.close()
        raise
    return connection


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


def replay_events(path):
    previous = -1
    with path.open(encoding='utf-8') as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                epoch, direction = row['epoch'], row['direction']
                if type(epoch) is not int or epoch < max(previous, 0):
                    raise ValueError('epochs must be nonnegative and nondecreasing')
                previous = epoch
                if direction in ('in', 'out'):
                    data = bytes.fromhex(row['data'])
                    if len(data) > MAX_DATAGRAM or row['size'] != len(data):
                        raise ValueError('invalid UDP datagram size')
                    if direction == 'in':
                        yield epoch, data
                elif direction == 'error':
                    if row['operation'] == 'receive':
                        yield epoch, None
                else:
                    raise ValueError('unknown direction')
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f'{path}:{line_number}: invalid WAP UDP trace: {error}') from error


def receive_task(machine, task):
    pool, count, stride = (machine.u32(address) for address in (0x660, 0x664, 0x668))
    if (pool, count, stride) != (0x1A3C, 50, 0x40):
        return False
    if not pool <= task < pool + count * stride or (task - pool) % stride:
        return False
    stack = machine.u32(task + 0x18)
    return 0x03000000 <= stack < 0x03400000 and machine.u32(stack) == WAP_TASK_ENTRY


class WapUdp:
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
        self.address = (endpoint(args.wap_udp_adapter, args.allow_nonloopback)
                        if args.wap_udp_adapter is not None else None)
        self.replay = (list(replay_events(args.wap_udp_replay))
                       if args.wap_udp_replay is not None else None)
        self.path = args.wap_udp_trace or output / 'wap-udp.jsonl'
        # Exclusive creation protects input checkpoints, captures and traces.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.trace = self.path.open('x', encoding='utf-8', buffering=1)
        self.socket = None
        self.machine = None
        self.hooks = []
        self.ingress = deque()
        self.replay_cursor = 0
        self.route = None
        self.callback = None
        self.counts = dict(sent=0, received=0, pulled=0, indicated=0, errors=0)
        try:
            if self.address is not None:
                self.set_live_enabled(True)
        except BaseException:
            self.close()
            raise

    def set_live_enabled(self, enabled):
        if enabled and self.socket is None:
            self.socket = _connect_udp(self.address)
        elif not enabled and self.socket is not None:
            self.socket.close()
            self.socket = None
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
        self.replay_cursor = 0
        if self.replay is not None:
            while (self.replay_cursor < len(self.replay)
                   and self.replay[self.replay_cursor][0] <= machine.quanta):
                self.replay_cursor += 1
        try:
            for address in (*CALLERS, PUMP):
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

    def close(self):
        self.detach()
        if self.socket is not None:
            self.socket.close()
            self.socket = None
        self.trace.close()

    def log(self, direction, data=None, **fields):
        if data is not None:
            fields.update(size=len(data), data=data.hex())
        self.trace.write(json.dumps(dict(epoch=self.machine.quanta, direction=direction, **fields)) + '\n')

    def accept(self, data):
        if data is None:
            self.log('error', operation='receive')
            self.counts['errors'] += 1
        else:
            self.log('in', data)
            self.counts['received'] += 1
        if self.route is not None:
            self.ingress.append((self.route, data))

    def advance(self):
        if self.replay is not None:
            while self.replay_cursor < len(self.replay):
                epoch, data = self.replay[self.replay_cursor]
                if epoch > self.machine.quanta:
                    break
                self.replay_cursor += 1
                self.accept(data)
            return
        if self.socket is None:
            return
        for _ in range(64):
            try:
                data = self.socket.recv(65535)
            except BlockingIOError:
                return
            except OSError:
                self.accept(None)
                return
            self.accept(data)

    def send(self, data):
        try:
            if self.socket is not None and self.socket.send(data) != len(data):
                raise OSError('Incomplete UDP send')
        except OSError as error:
            self.log('error', data, operation='send', detail=str(error))
            self.counts['errors'] += 1
            return -1
        self.log('out', data)
        self.counts['sent'] += 1
        return 0

    def instruction(self, _uc, pc, size, _data):
        machine = self.machine
        cpu = machine.cpu
        if machine.pending is not None or size != 2 or not cpu.cpsr & 0x20:
            return
        if pc == PUMP:
            self.pump()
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
            cpu.return_call(self.send(machine.read(pointer, length)))

    def pump(self):
        machine = self.machine
        cpu = machine.cpu
        task = machine.u32(CURRENT_TASK)
        if self.callback is not None:
            frame, sp, owner, _route, _data = self.callback
            if sp == cpu.reg(13) and owner == task:
                regs, cpsr = frame
                if cpu.cpsr & 0x1f != cpsr & 0x1f:
                    return
                self.callback = None
                machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
                for register, value in zip(CALLER_SAVED, regs):
                    cpu.set_reg(register, value)
            return
        # The GUI can send through WDP too. The platform delivers socket
        # indications in the WAP task, regardless of the sender's task.
        if not self.ingress or not receive_task(machine, task):
            return
        route, data = self.ingress.popleft()
        port, selector, _peer = route
        frame = tuple(cpu.reg(register) for register in CALLER_SAVED), cpu.cpsr
        self.callback = frame, cpu.reg(13), task, route, data
        self.counts['indicated'] += 1
        cpu.set_reg(0, 0)
        # The platform already translates the context when calling this seam.
        # At 03E6E64A–52 R1 gets the selector and R2 the original local port.
        cpu.set_reg(1, selector)
        cpu.set_reg(2, port)
        cpu.set_reg(14, PUMP | 1)
        cpu.branch((LINK_ERROR if data is None else READY) | 1)

    def pull(self, selector, port, peer_out, sp):
        machine = self.machine
        frame, saved_sp, task, route, data = self.callback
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
        self.callback = frame, saved_sp, task, route, None
        self.counts['pulled'] += 1
        return 0
