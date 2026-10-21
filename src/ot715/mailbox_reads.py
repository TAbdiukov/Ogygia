"""Native transport for the original outgoing-mailbox history copy.

Only successful staged TX halfwords are mirrored. The original LDRH still
executes, with live instruction/context/address guards, and every RX read
keeps the ordinary guarded reply-consumption path.
"""
import ctypes

from .dsp_mailbox import DspMailbox
from .dsp_guard import DspMailboxGuard
from .dsp_read_cache import DspReadCache
from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE


class MailboxReads:
    BASE, WINDOW, WORDS = 0x06000000, 0x06003804, 127
    PC = 0x03C39144
    _METHODS = ('read', 'write', '_access', '_offline', '_context', 'advance',
                '_publish_reply', '_event')
    _CANONICAL = tuple(getattr(DspMailbox, name) for name in _METHODS)
    _WORD_STAGED = DspMailboxGuard.word_staged

    def __init__(self, machine, cache):
        from .machine import OT715Machine
        self.machine, self.cache = machine, cache
        self.mailbox = machine.dsp_mailbox
        self._trace = getattr(self.mailbox, 'trace', None)
        self._input_trace = machine._input_trace
        self._guard = getattr(self.mailbox, 'guard', None)
        self._context_function = OT715Machine.context
        self._routes = tuple(machine.devices.routes)
        passive = (machine._input_trace is None or
                   type(self._trace).__dict__.get('deferred_events') is True)
        self.supported = bool(getattr(cache, 'live_scalar_reads_available', False)
            and len(machine.firmware.data) == EXPECTED_SIZE
            and machine.firmware.sha256 == EXPECTED_SHA256
            and machine.irq_gate_reads is not None and machine.irq_gate_reads.supported
            and not machine.devices.trace_mmio and passive)
        self.running = False
        self.fast_reads = 0
        self._sources = {}
        self._authorized = set()
        self._learned = set()
        self._proof_pending = False

    @classmethod
    def handles(cls, address):
        return (cls.WINDOW <= address < cls.WINDOW + 4*cls.WORDS
                and (address-cls.WINDOW) % 4 == 0)

    @property
    def enabled(self):
        return self.supported and self.machine.irq_gate_reads.enabled

    def _valid(self):
        mailbox, machine = self.mailbox, self.machine
        context = getattr(mailbox, 'context', None)
        return (type(mailbox) is DspMailbox and machine.dsp_mailbox is mailbox
            and mailbox.offline is True and mailbox.trace is self._trace
            and machine._input_trace is self._input_trace
            and mailbox.active is None and mailbox.packet is None and mailbox.reply is None
            and not machine.devices.trace_mmio and machine.pending is None
            and not machine.irq_boundary.replaying
            and tuple(machine.devices.routes) == self._routes
            and getattr(context, '__self__', None) is machine
            and getattr(context, '__func__', None) is self._context_function
            and getattr(machine.context, '__func__', None) is self._context_function
            and all(getattr(getattr(mailbox, name), '__func__', None) is original
                    for name, original in zip(self._METHODS, self._CANONICAL))
            and mailbox.WINDOW == self.WINDOW and mailbox.MAX_WORDS == self.WORDS
            and mailbox.HEADER == self.WINDOW-4 and mailbox.CONTROL == 0x06004000
            and mailbox.guard is self._guard and type(self._guard) is DspMailboxGuard
            and getattr(self._guard.word_staged, '__func__', None) is type(self)._WORD_STAGED
            and type(mailbox.staged) is dict
            and all(type(index) is int and 0 <= index < self.WORDS
                    and type(value) is int and 0 <= value <= 0xffff
                    and machine.devices._device(self.WINDOW+4*index, 2) is mailbox
                    for index, value in mailbox.staged.items()))

    def _revoke(self):
        if self._authorized:
            self.cache.clear_scalar_values(address-self.BASE for address in self._authorized)
            self._authorized.clear()

    def before_cpu(self):
        self.running = bool(self.enabled and self.machine.irq_gate_reads.running)
        if not self.running:
            self._revoke()
            return
        mailbox = self.mailbox
        # An empty window cannot authorize a read. Delay the full consumer/
        # callback proof until its first actual staging store, rather than
        # repeatedly proving an unused mailbox on every short CPU interval.
        if (type(mailbox) is DspMailbox and type(mailbox.staged) is dict
                and not mailbox.staged and mailbox.active is None
                and mailbox.packet is None and mailbox.reply is None):
            self._revoke()
            self._proof_pending = True
            return
        if not self._valid():
            self.rebind()
            return
        self._proof_pending = False
        current = {self.WINDOW+4*index for index in self.mailbox.staged}
        retired = self._authorized-current
        if retired:
            self.cache.clear_scalar_values(address-self.BASE for address in retired)
        refreshed = []
        for index, value in self.mailbox.staged.items():
            address = self.WINDOW+4*index
            source = self._sources.get(address)
            if source is None:
                self._sources[address] = source = ctypes.c_uint32()
            source.value = value
            if address not in self._authorized and address in self._learned:
                refreshed.append((address-self.BASE, value))
        if refreshed:
            self.cache.publish_scalar_values(refreshed)
        self._authorized = current

    def after_write(self, address, width, value):
        if not self.running:
            return
        # Only these canonical mailbox writes can change its TX/RX ownership
        # within an interval. Every accepted staging store still executes its
        # original Python policy, including word_staged() provenance.
        if address in (self.WINDOW-4, 0x06004000):
            self.rebind()
            return
        if not self.handles(address):
            return
        if self._proof_pending:
            if not self._valid():
                self.rebind()
                return
            self._proof_pending = False
        index = (address-self.WINDOW)//4
        mailbox = self.mailbox
        if (width != 2 or type(value) is not int
                or mailbox.guard is not self._guard
                or getattr(self._guard.word_staged, '__func__', None) is not type(self)._WORD_STAGED
                or getattr(mailbox.write, '__func__', None) is not self._CANONICAL[1]
                or mailbox.active is not None or mailbox.packet is not None or mailbox.reply is not None
                or self.machine.devices._device(address, width) is not mailbox
                or self.mailbox.staged.get(index) != value):
            self.rebind()
            return
        source = self._sources.get(address)
        if source is None:
            self._sources[address] = source = ctypes.c_uint32()
        source.value = value
        if address not in self._authorized and address in self._learned:
            self.cache.set_scalar_value(address-self.BASE, value)
        self._authorized.add(address)

    def observe(self, address, width, value):
        if (not self.running or width != 2 or address not in self._authorized
                or self.machine.pending is not None or self.mailbox.reply is not None
                or self._sources[address].value != value):
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        if pc != self.PC or cpsr & 0x3f != 0x33:
            return
        code = self.machine.firmware.data[pc-0x03A00000:pc-0x03A00000+2]
        if len(code) != 2 or self.machine.read(pc, 2) != code:
            return
        opcode = int.from_bytes(code, 'little')
        rn, addend = (opcode >> 3) & 7, ((opcode >> 6) & 31)*2
        if opcode & 0xf800 != 0x8800 or cpu.reg(rn)+addend != address:
            return
        repeat = self.machine.devices._polls[(pc, address, width)][1]
        if self.cache.learn_scalar_read(offset=address-self.BASE, pc=pc, cpsr=cpsr,
                code=code, address_register=DspReadCache.REGISTERS[rn],
                address_addend=addend, value=value, repeat=repeat,
                stable_across_writes=True, source=self._sources[address], shift=0):
            self._learned.add(address)

    def record(self, address, pc, cpsr, value):
        # The journal owns the value accepted at the original load. Later
        # changes to its live source cannot reinterpret that earlier read.
        if (address not in self._sources or pc != self.PC or cpsr & 0x3f != 0x33):
            raise RuntimeError('OT715 native mailbox read lost its staged TX proof')
        self.fast_reads += 1

    def finish_cpu(self):
        self.running = False

    def rebind(self):
        self.running = False
        self._proof_pending = False
        self._revoke()

    def close(self):
        self.rebind()
        self.supported = False
