"""Opt-in host text through the original GUI semantic-character queue.

Physical handset codes are not Unicode. This bridge runs the original
sub_1BF080 character producer on a safe GUI task stack and restores all CPU
state. Original widgets decide whether a character is valid in their context.
"""
from collections import Counter, deque
from unicorn import UC_HOOK_CODE, UcError
from .trace import Trap


class NativeTextInput:
    PRODUCER = 0x1BF080
    DISPATCH = 0x1428C0
    SIGNATURES = {
        PRODUCER: bytes.fromhex('b0b584b0041c16480f1c051c0ccd02a90cc1'),
        DISPATCH: bytes.fromhex('f0b584b0f14e071c30ce406802a930c1ef4a'),
        0x29740: bytes.fromhex('f7b582b0c81d053005042d0c01235b03'),
        0x27F9C: bytes.fromhex('f3b581b04468071c4648002c444e1dd1'),
    }
    MAX_PENDING = 256

    def __init__(self, machine):
        self.machine, self.cpu = machine, machine.cpu
        self.pending = deque()
        self.active = self.saved = None
        self.counts = Counter()
        self.recent = deque(maxlen=32)
        memory = machine.config['memory']
        self.sentinel = memory['hle_base'] + memory['hle_size'] - 24
        self.hooks = [
            machine.uc.hook_add(UC_HOOK_CODE, self._dispatch_hook,
                begin=machine.code_base+self.DISPATCH, end=machine.code_base+self.DISPATCH),
            machine.uc.hook_add(UC_HOOK_CODE, self._return_hook,
                begin=self.sentinel, end=self.sentinel),
        ]

    @property
    def enabled(self):
        return self.machine.config['input'].get('allow_any', False)

    @staticmethod
    def unsupported(character):
        code = ord(character)
        if not character.isprintable():
            return 'control or non-printing character'
        if code > 0xffff or 0xd800 <= code <= 0xdfff:
            return 'outside the firmware single-u16 character range'
        if 0x2100 <= code <= 0x2214:
            return 'reserved firmware command-code range'
        return None

    def queue_text(self, text):
        if not isinstance(text, str):
            raise TypeError('Host text must be a string')
        accepted, rejected = [], []
        for char in text:
            reason = 'Allow any input is disabled' if not self.enabled else self.unsupported(char)
            if reason is None and len(self.pending) >= self.MAX_PENDING:
                reason = 'host text queue is full'
            if reason:
                rejected.append(dict(codepoint=ord(char), reason=reason))
                self.counts['rejected'] += 1
            else:
                self.pending.append(ord(char))
                accepted.append(ord(char))
                self.counts['queued'] += 1
        result = dict(accepted=accepted, rejected=rejected)
        self.machine.trace('key', 'host_text', **result)
        return result

    def cancel_pending(self):
        count = len(self.pending)
        self.pending.clear()
        self.counts['cancelled'] += count
        return count

    def _contract(self):
        m = self.machine
        return all(m.read(m.code_base+offset, len(sig)) == sig
                   for offset, sig in self.SIGNATURES.items())

    def _safe_context(self):
        m = self.machine
        if (m.kernel is not None or not self.enabled or not self.pending or self.active
                or self.cpu.reg(15) != m.code_base + self.DISPATCH):
            return None
        for name in ('sim', 'at', 'network', 'audio_worker'):
            service = getattr(m, name, None)
            if service is not None and service.active:
                return None
        info = m.callbacks._safe_context()
        if not info or info['logical_id'] != 64:
            return None
        callback = m.callbacks.active
        if callback and callback['origin_tcb'] == info['tcb']:
            return None
        # A pending native layout transition suppresses the character producer;
        # wait for the original input method to settle instead of losing text.
        if m.u32(0x08141A40):
            return None
        return info

    def _dispatch_hook(self, uc, address, size, data):
        try:
            if self._safe_context() is not None:
                self.machine.pending = ('text_ready', None)
                uc.emu_stop()
        except (Trap, UcError) as error:
            self.machine.pending = ('trap', str(error))
            uc.emu_stop()

    def maybe_start(self):
        info = self._safe_context()
        if info is None:
            return False
        if not self._contract() or not self.cpu.cpsr & 32:
            raise Trap('Native semantic-character callback contract changed')
        codepoint = self.pending.popleft()
        self.saved = self.cpu.save()
        self.active = dict(codepoint=codepoint, origin_tcb=info['tcb'],
            origin_sp=self.cpu.reg(13), saved_cpu=self.cpu.snapshot())
        self.cpu.set_reg(0, codepoint)
        # Committed character; unlike a physical key press this is not a
        # handset key-down/key-up pair or a multi-tap provisional replacement.
        self.cpu.set_reg(1, 1)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch((self.machine.code_base+self.PRODUCER) | 1)
        self.machine.trace('key', 'native_text_start', codepoint=codepoint,
                           message_id=0x2309, action=1)
        return True

    def _return_hook(self, uc, address, size, data):
        self.machine.pending = (('text_return', None) if self.active
                                else ('trap', 'Unexpected native text return'))
        uc.emu_stop()

    def on_return(self):
        work, m = self.active, self.machine
        if not work or self.saved is None or self.cpu.reg(15) != self.sentinel:
            raise Trap('Native text completion without matching callback')
        info = m.native.current()
        if (not info or info['tcb'] != work['origin_tcb'] or
                self.cpu.reg(13) != work['origin_sp']):
            raise Trap('Native text callback returned on a different task or stack')
        self.cpu.restore(self.saved)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('Native text callback CPU context restoration failed')
        self.counts['completed'] += 1
        row = dict(codepoint=work['codepoint'], tick=m.virtual_ticks)
        self.recent.append(row)
        m.trace('key', 'native_text_complete', **row)
        self.saved = self.active = None
        return True

    def snapshot(self):
        return dict(enabled=self.enabled, pending=list(self.pending),
            active=self.active, counts=dict(self.counts), recent=list(self.recent),
            sentinel=self.sentinel,
            mechanism='original GUI task semantic 0x2309 character producer; full CPU context restored')
