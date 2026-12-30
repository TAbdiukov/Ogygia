"""Explicit local mobility endpoint; the original firmware owns UI/AT state.

Requests at the native send boundary are consumed with the original message
free routine. Replies use the original allocator and sender, on a safe native
stack, and restore the complete interrupted CPU context. No RF service exists.
"""
from collections import deque, Counter
import struct
from unicorn import UC_HOOK_CODE, UcError
from .trace import Trap
from .local_operator import encode_operator_block


class NativeLocalNetwork:
    SEND = 0x296D8
    ALLOC = 0x29740
    FREE = 0x29AFA
    ALLOC_BUFFER = 0x26264
    FREE_BUFFER = 0x26370
    SIGNATURES = {
        SEND: bytes.fromhex('80b583b00f1c09680a394871'),
        ALLOC: bytes.fromhex('f7b582b0c81d053005042d0c'),
        FREE: bytes.fromhex('90b582b0071c2c4c00682168'),
    }
    REQUESTS = {0x501: (136, 0x506), 0x505: (148, 0x508)}

    def __init__(self, machine):
        self.machine, self.cpu = machine, machine.cpu
        self.enabled = machine.config['network']['local_registration']
        self.name = encode_operator_block(machine.config['sim']['operator_name']) if self.enabled else None
        imsi = machine.config['sim']['imsi']
        self.mcc, self.mnc = int(imsi[:3], 16), int(imsi[3:5], 16)
        self.pending = deque()
        self.active = None
        self.saved = None
        self.registered = False
        self.counts = Counter()
        self.recent = deque(maxlen=24)
        mem = machine.config['memory']
        self.sentinel = mem['hle_base'] + mem['hle_size'] - 20
        self.hooks = []
        if self.enabled:
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._send_hook,
                begin=machine.code_base + self.SEND, end=machine.code_base + self.SEND))
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                begin=self.sentinel, end=self.sentinel))

    def _record(self, event, **fields):
        self.counts[event] += 1
        row = dict(event=event, tick=self.machine.virtual_ticks, **fields)
        self.recent.append(row)
        self.machine.trace('network', event, **fields)

    def _contract(self):
        m = self.machine
        return all(
            m.read(m.code_base + off, len(sig)) == sig for off, sig in self.SIGNATURES.items())

    def _ready(self):
        sim = self.machine.sim
        return sim.card.inserted and sim.card.pin_verified and sim.firmware_ready

    def _registration(self):
        # Native CEF0C: absent optional BCCH and auxiliary records are explicit
        # zero presence flags. This is a local test PLMN and cell, not RF data.
        return (struct.pack('<HHI', self.mcc, self.mnc, 1) + bytes(132 + 20)
                + struct.pack('<HBBI', 1, 0, 0, 0))

    @staticmethod
    def unavailable(payload):
        transaction, initiator, service, _ = payload
        protocol, destination = {1:(3,21), 2:(3,21), 4:(9,26), 8:(11,24)}.get(service, (15,23))
        # Original CAE80 unavailable branch -> CB2FC -> CB42C, cause 0x3203.
        return destination, bytes([protocol, transaction, initiator, 0, 3, 0x32, 0, 0])

    def _queue(self, destination, event, payload, kind, **fields):
        if len(self.pending) >= 32:
            raise Trap('Local network response queue exceeded its bounded capacity')
        self.pending.append(dict(destination=destination, event=event, payload=payload, kind=kind, **fields))

    def queue_wap(self, event, payload, *, datagram=None, release=None):
        self._queue(75, event, payload, 'wap', source=57, datagram=datagram, release=release)

    def _send_hook(self, uc, address, size, data):
        try:
            m = self.machine
            destination, envelope = self.cpu.reg(0), self.cpu.reg(1)
            if destination not in (19, 29, 64):
                return
            descriptor = m.u32(envelope)
            info = m.native.message_info(descriptor - 10)
            if not info:
                return
            event, source, length = info['event'], info['source'], info['payload_length']
            payload = descriptor + 2
            # Native status production/consumption stays original. Only the
            # provider record supplied by this local endpoint is substituted.
            if destination in (29,64) and source == 61 and event == 0x2f01 and length == 124:
                status = m.read(payload, 12)
                if status[1] == 0 and self._ready() and status[8:12] == struct.pack('<HH', self.mcc, self.mnc):
                    if not self.cpu.cpsr & 32 or not self._contract() or m.native.current_id() != 61:
                        raise Trap('Local operator native message contract changed')
                    m.write(payload + 12, self.name)
                    if not self.registered:
                        self._record('registered', operator=m.sim.card.operator_name, mcc=self.mcc, mnc=self.mnc)
                    self.registered = True
                elif status[1] != 0:
                    self.registered = False
                return
            if destination != 19:
                return
            recognized = (source == 61 and event in self.REQUESTS) or (event == 0x1802 and source in (21,23,24,26))
            if recognized and (not self.cpu.cpsr & 32 or not self._contract() or m.native.current_id() != source):
                raise Trap('Local network native send/free contract changed')
            if source == 61 and event in self.REQUESTS:
                expected, response = self.REQUESTS[event]
                if length != expected:
                    raise Trap('Local mobility request length differs from the native contract')
                # Manual searches specify a PLMN; only this single local cell
                # is represented. Native UI retains selection/error handling.
                self._queue(61, response, self._registration(), 'scan' if event == 0x501 else 'register')
            elif event == 0x1802 and source in (21,23,24,26):
                if length != 4:
                    raise Trap('Local service establishment request length changed')
                target, reply = self.unavailable(m.read(payload, 4))
                if target != source:
                    raise Trap('Local service class and native source task disagree')
                self._queue(target, 0x180b, reply, 'unavailable')
            else:
                return
            self._record('request_consumed', source=source, request=event, length=length)
            # Tail-call the original free routine instead of sending this
            # request to the absent RF endpoint; original LR/SP are retained.
            self.cpu.set_reg(0, envelope)
            self.cpu.branch((m.code_base + self.FREE) | 1)
        except (Trap, UcError) as error:
            m.pending = ('trap', str(error))
            uc.emu_stop()

    def maybe_start(self):
        m = self.machine
        if not self.enabled or self.active is not None or m.callbacks.active or not self.pending:
            return False
        if not m.sim.card.inserted:
            self.registered = False
            self.pending = deque(w for w in self.pending if w['kind'] != 'register')
            if not self.pending:
                return False
        if self.pending[0]['kind'] == 'register' and not self._ready():
            return False
        info = m.callbacks._safe_context()
        if info is None or info['logical_id'] == self.pending[0]['destination']:
            return False
        if not m.u32(m.native.queue_table + self.pending[0]['destination'] * 4):
            return False
        if not self._contract():
            raise Trap('Local network native allocation contract changed')
        work = self.pending.popleft()
        sp = self.cpu.reg(13)
        scratch = (sp - 32) & ~7
        self.saved = self.cpu.save()
        self.active = dict(work, stage='allocate', tcb=info['tcb'], task=info['logical_id'],
            origin_sp=sp, scratch=scratch, original_scratch=m.read(scratch, sp-scratch),
            saved_cpu=self.cpu.snapshot())
        m.write(scratch, bytes(sp-scratch))
        self.cpu.set_reg(13, scratch)
        if work.get('release') is not None:
            self.active['stage'] = 'free_buffer'
            m.w32(scratch+8, work['release'])
            self._call(self.FREE_BUFFER, [scratch+8, 1])
        elif work.get('datagram') is not None:
            self.active['stage'] = 'allocate_buffer'
            self._call(self.ALLOC_BUFFER, [len(work['datagram'])+2, scratch+8, 1])
        else:
            self._allocate_response()
        return True

    def _allocate_response(self):
        work = self.active
        work['stage'] = 'allocate'
        scratch = work['scratch']
        self._call(self.ALLOC, [work['event'], len(work['payload']), scratch])

    def _call(self, offset, args):
        for i, value in enumerate(args): self.cpu.set_reg(i, value)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch((self.machine.code_base + offset) | 1)

    def _returned_hook(self, uc, address, size, data):
        self.machine.pending = ('network_return', None) if self.active else ('trap', 'Unexpected local network return')
        uc.emu_stop()

    def on_return(self):
        m, work = self.machine, self.active
        if not work or self.saved is None or self.cpu.reg(15) != self.sentinel:
            raise Trap('Local network return without a matching saved context')
        info = m.native.current()
        if info is None or info['tcb'] != work['tcb'] or self.cpu.reg(13) != work['scratch']:
            raise Trap('Local network callback returned on a different task or stack')
        if work['stage'] == 'allocate_buffer':
            pointer = m.u32(work['scratch']+8)
            data = work.pop('datagram')
            if not pointer:
                raise Trap('Original allocation could not reserve a WAP receive buffer')
            m.write(pointer, data)
            work['payload'] = work['payload'][:20] + struct.pack('<I', pointer)
            self._allocate_response()
            return False
        if work['stage'] == 'free_buffer':
            self._allocate_response()
            return False
        if work['stage'] == 'allocate':
            descriptor, payload = m.u32(work['scratch']), m.u32(work['scratch']+4)
            if not descriptor or payload != descriptor + 2 or m.read(descriptor,2) != struct.pack('<H',work['event']):
                raise Trap('Original allocation returned an invalid local network message')
            m.write(payload, work['payload'])
            m.write(descriptor-6, bytes([work.get('source', 19)]))
            work['stage'] = 'send'
            self._call(self.SEND, [work['destination'], work['scratch']])
            return False
        if work['stage'] != 'send':
            raise Trap('Local network callback has an unknown stage')
        m.write(work['scratch'], work['original_scratch'])
        self.cpu.restore(self.saved)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('Local network CPU context restoration failed')
        self._record('reply_sent', kind=work['kind'], reply=work['event'], destination=work['destination'])
        self.active, self.saved = None, None
        return True

    def snapshot(self):
        def public(work):
            return {k:v for k,v in work.items() if k not in ('payload','original_scratch','saved_cpu','datagram')}
        return dict(enabled=self.enabled, registered=self.registered and self._ready(),
            operator_name=self.machine.sim.card.operator_name,
            active=public(self.active) if self.active else None,
            pending=[public(w) for w in self.pending], counts=dict(self.counts), recent=list(self.recent),
            semantics='local registration only; original native unavailable responses; no RF or network service')
