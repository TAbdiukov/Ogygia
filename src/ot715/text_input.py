"""Opt-in host characters through original OT text-widget and view APIs.

This is a host input compatibility boundary, not a physical keyboard model.
At a verified native kernel wait boundary, run the original commit, encoded
insertion and redraw routines on the interrupted stack. Restore the entire
CPU context and argument frame afterwards. No host writes target UI buffers,
widget state, RTOS records, firmware, or display pixels.
"""
from collections import Counter, deque
from hashlib import sha256

from phoneemu.errors import Trap
from .text_targets import focused_text_target
from .poll_cache import PollReadCache


class NativeTextInput:
    IMAGE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
    COMMIT, INSERT, REFRESH = 0x03E0D138, 0x03E0EDD0, 0x03DC2728
    MAX_PENDING = 256
    FRAME_SIZE = 8
    CODE_RANGES = ((0x03DC1E16, 0x03DC1E5A), (0x03DC21F4, 0x03DC24DA),
                   (0x03DC2728, 0x03DC2760), (0x03E0D00C, 0x03E0D138),
                   (0x03E0D138, 0x03E0D16A), (0x03E0EDD0, 0x03E0EF78),
                   (0x03E0DD72, 0x03E0E100), (0x03E0E23E, 0x03E0E602),
                   (0x03E0ECCC, 0x03E0EDD0), (0x03DEB840, 0x03DEB890),
                   (0x03DF10CE, 0x03DF125A), (0x03DFF270, 0x03DFFD44))

    def __init__(self, machine):
        self.machine, self.cpu = machine, machine.cpu
        self.enabled = False
        self.pending = deque()
        self.active = self.saved = self.return_hook = None
        self.counts = Counter()
        self.recent = deque(maxlen=32)
        image = machine.firmware.data
        self.supported = (len(image) == 0x600000
                          and machine.firmware.sha256 == self.IMAGE_SHA256
                          and sha256(image).hexdigest() == self.IMAGE_SHA256)
        self.code = [(start, image[start - 0x03A00000:end - 0x03A00000])
                     for start, end in self.CODE_RANGES] if self.supported else []

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('OT715 direct typing selection must be boolean')
        self.enabled = enabled
        if not enabled:
            self.cancel_pending()

    @staticmethod
    def encode(character, numeric=False):
        if numeric:
            return character.encode('ascii')  # Preserve native number-field representation.
        # Native 80-prefixed strings use big-endian u16 character codes.
        # Use this original wide representation even for ASCII, avoiding the
        # firmware's separate legacy single-byte/GSM character mapping.
        return b'\x80' + ord(character).to_bytes(2, 'big')

    def queue_text(self, text):
        if not isinstance(text, str):
            raise TypeError('Host text must be a string')
        target = focused_text_target(self.machine) if self.supported and self.enabled else None
        accepted, rejected = [], []
        for character in text:
            code = ord(character)
            reason = None
            if not self.enabled:
                reason = 'Direct typing is disabled'
            elif not self.supported:
                reason = 'Direct typing is not supported by this firmware image'
            elif not character.isprintable() or code > 0xFFFF or 0xD800 <= code <= 0xDFFF:
                reason = 'Use printable characters within the native u16 character range'
            elif target is None:
                reason = 'Open a text field in the phone first'
            elif target['encoding_is_numeric'] and character not in target['native_numeric_characters']:
                reason = 'Use the characters supported by this phone number field'
            elif len(self.pending) >= self.MAX_PENDING:
                reason = 'Direct typing queue is full'
            if reason is not None:
                rejected.append(dict(codepoint=code, reason=reason))
                self.counts['rejected'] += 1
            else:
                self.pending.append(dict(codepoint=code, target=dict(target)))
                accepted.append(code)
                self.counts['queued'] += 1
        result = dict(accepted=accepted, rejected=rejected)
        self.machine.trace('keypad', 'host_text', **result)
        return result

    def cancel_pending(self):
        count = len(self.pending)
        self.pending.clear()
        self.counts['cancelled'] += count
        return count

    def _validate_code(self):
        if not self.supported or any(self.machine.read(pc, len(expected)) != expected
                                     for pc, expected in self.code):
            raise Trap('OT715 direct typing original code contract changed')

    def _safe_boundary(self):
        m, cpu = self.machine, self.cpu
        idle = m.power_idle
        if (cpu.cpsr & 0x3F != 0x33 or m.irq.gate_depth != 1
                or m.device_transaction is not None
                or m._frame_service_depth or m.irq_boundary.running
                or m.irq_boundary.replaying or m.irq_boundary.transaction is not None):
            return False
        # The committed DSP-snapshot loop is also a kernel wait: the editor
        # does not necessarily use power-command2. Do not hijack a GUI call,
        # unfinished device access, or arbitrary SVC execution. Preserve its
        # pending frame request and every interrupted instruction/register.
        pc = cpu.reg(15)
        poll = (pc in (PollReadCache.PC, PollReadCache.PC + 2, PollReadCache.PC + 4)
                and cpu.reg(3) + 8 == PollReadCache.ADDRESS
                and m.read(PollReadCache.PC, len(PollReadCache.CODE)) == PollReadCache.CODE
                and m.dsp.frame_requested
                and (pc == PollReadCache.PC or cpu.reg(1) == 0))
        sleeping = (idle is not None and idle.sleeping and not idle.requested
                    and idle.saved is not None and pc == idle.resume_pc
                    and cpu.reg(13) == idle.saved['registers'][13])
        # A low SVC stack poll can be inside a nested IRQ. Require the
        # original current task's own observed allocation, with downward
        # space for native calls. The reserve is a conservative host bridge
        # guard, not a hardware stack-size claim.
        task = next((task for task in m.tasks if task['tcb'] == m.u32(0x25D4)), None)
        return (task is not None and (poll or sleeping)
                and m.u32(task['tcb'] + 0x18) == task['stack_base']
                and m.u32(task['tcb'] + 0x1C) == task['stack_size']
                and task['stack_base'] + 0x100 <= cpu.reg(13)
                <= task['stack_base'] + task['stack_size'])

    @staticmethod
    def _identity(target):
        return target['identity']

    def maybe_start(self):
        if self.active or not self.enabled or not self.pending or not self._safe_boundary():
            return False
        self._validate_code()
        target = focused_text_target(self.machine)
        work = self.pending.popleft()
        if target is None or self._identity(target) != self._identity(work['target']):
            self.counts['discarded_context'] += 1
            return False  # Never carry characters into a later/different editor.
        sp = self.cpu.reg(13)
        if sp & 3:
            raise Trap('OT715 direct typing requires an aligned native idle stack')
        frame = sp - self.FRAME_SIZE
        old = self.machine.read(frame, self.FRAME_SIZE)
        self.saved = self.cpu.save()
        self.active = dict(work, phase=0, origin_cpu=self.cpu.snapshot(),
                           origin_tcb=self.machine.u32(0x25D4), return_pc=self.cpu.reg(15),
                           gate_depth=self.machine.irq.gate_depth,
                           frame=frame, old_frame=old)
        self.return_hook = self.machine._code_hook(self._returned, self.active['return_pc'])
        encoded = self.encode(chr(work['codepoint']), target['encoding_is_numeric'])
        self.active['encoded_length'] = len(encoded)
        self.machine.write(frame, encoded.ljust(self.FRAME_SIZE, b'\0'))
        self.cpu.set_reg(13, frame)
        self._call_phase()
        self.machine.trace('keypad', 'native_text_start', codepoint=work['codepoint'],
                           widget=target['id'], policy='native encoded text and view APIs at kernel wait',
                           **self.machine.context())
        return True

    def _call_phase(self):
        work = self.active
        self.cpu.set_reg(0, work['target']['id'])
        if work['phase'] == 1:
            self.cpu.set_reg(1, work['encoded_length'])
            self.cpu.set_reg(2, work['frame'])
            pc = self.INSERT
        elif work['phase'] == 3:
            self.cpu.set_reg(0, 0)
            for register in (1, 2, 3): self.cpu.set_reg(register, 0)
            pc = self.REFRESH
        else:
            pc = self.COMMIT
        self.cpu.set_reg(14, work['return_pc'] | 1)
        self.cpu.branch(pc | 1)

    def _returned(self, uc, address, size, data):
        if (self.active is not None and self.cpu.reg(13) == self.active['frame']
                and self.machine.u32(0x25D4) == self.active['origin_tcb']):
            self.machine.pending = ('host_text_return', None)
            uc.emu_stop()

    def on_return(self):
        work = self.active
        if (work is None or self.cpu.reg(15) != work['return_pc']
                or self.cpu.reg(13) != work['frame']
                or self.machine.u32(0x25D4) != work['origin_tcb']):
            raise Trap('OT715 direct typing returned on a different task or stack')
        self._validate_code()
        target = focused_text_target(self.machine)
        if target is None or self._identity(target) != self._identity(work['target']):
            raise Trap('OT715 direct typing target changed during its native callback')
        if work['phase'] == 1:
            work['insert_result'] = self.cpu.reg(0)
        if work['phase'] < 3:
            work['phase'] += 1
            self._call_phase()
            return
        if self.machine.irq.gate_depth != work['gate_depth']:
            raise Trap('OT715 direct typing changed the interrupted IRQ gate depth')
        self.machine.uc.hook_del(self.return_hook)
        self.return_hook = None
        self.machine.write(work['frame'], work['old_frame'])
        self.cpu.restore(self.saved)
        if self.cpu.snapshot() != work['origin_cpu']:
            raise Trap('OT715 direct typing CPU restoration failed')
        row = dict(codepoint=work['codepoint'], widget=work['target']['id'], time=self.machine.time,
                   result=work['insert_result'])
        self.counts['completed'] += 1
        if work['insert_result'] != 0:
            self.counts['native_rejected'] += 1
        self.recent.append(row)
        self.active = self.saved = None
        self.machine.trace('keypad', 'native_text_complete', **row)

    def before_save(self):
        if self.active:
            raise ValueError('Finish the native direct typing callback before saving')
        self.cancel_pending()  # Host keystrokes are not resumable handset state.

    def snapshot(self):
        return dict(enabled=self.enabled, supported=self.supported, pending=len(self.pending),
                    active=self.active is not None, counts=dict(self.counts), recent=list(self.recent),
                    mechanism='original encoded insertion, cursor commit and original view redraw',
                    scope='opt-in host input compatibility; physical keypad and RTOS remain native')

    def close(self):
        self.cancel_pending()
        if self.return_hook is not None:
            self.machine.uc.hook_del(self.return_hook)
            self.return_hook = None
