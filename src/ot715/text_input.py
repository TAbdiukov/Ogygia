"""Opt-in host characters through original OT text-widget and view APIs.

This is a host input compatibility boundary, not a physical keyboard model.
At a verified native kernel wait boundary, run the original commit, encoded
insertion and redraw routines on the interrupted stack. The separate WAP
toolkit lays out its UTF-8 field and wakes its own worker for drawing. Restore the entire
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
    WAP_LOCK, WAP_UNLOCK = 0x03E7FE7E, 0x03E7FF94
    WAP_VALIDATE, WAP_INSERT, WAP_CURSOR = 0x03EABC10, 0x03EAD7B6, 0x03EAD6A2
    WAP_LAYOUT, WAP_REDRAW, WAP_TIMER = 0x03EA82FC, 0x03E7A916, 0x03EA37B8
    WAP_NOOP = 0x03EA3A8C
    WAP_TIMER_COUNT = 0x030D2DDC
    MAX_REFRESH_RETRIES = 3
    MAX_PENDING = 256
    FRAME_SIZE = 8
    CODE_RANGES = ((0x03DC1E16, 0x03DC1E5A), (0x03DC21F4, 0x03DC24DA),
                   (0x03DC2728, 0x03DC2760), (0x03E0D00C, 0x03E0D138),
                   (0x03E0D138, 0x03E0D16A), (0x03E0EDD0, 0x03E0EF78),
                   (0x03E0DD72, 0x03E0E100), (0x03E0E23E, 0x03E0E602),
                   (0x03E0ECCC, 0x03E0EDD0), (0x03DEB840, 0x03DEB890),
                   (0x03DF10CE, 0x03DF125A), (0x03DFF270, 0x03DFFD44),
                   (0x03E7F72A, 0x03E80032), (0x03EABC10, 0x03EABD02),
                   (0x03EAD5F2, 0x03EAD93A), (0x03EA82FC, 0x03EA8382),
                   (0x03E7A916, 0x03E7A9AC), (0x03EA37B8, 0x03EA3870),
                   (0x03EA3A8C, 0x03EA3A90), (0x03E5CB34, 0x03E5CB92))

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
            elif (target.get('kind') == 'wap_address'
                  and target['characters'] + sum(self._identity(work['target']) == self._identity(target)
                      for work in self.pending) >= target['max_characters']):
                reason = 'The phone text field is full'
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
        # A committed character can still require its native redraw timer.
        # Finish that already-started refresh even if typing is switched off.
        refreshes = [work for work in self.pending if work.get('refresh_only')]
        count = len(self.pending) - len(refreshes)
        self.pending.clear()
        self.pending.extend(refreshes)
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
        reserve = 0x200 if self.pending and self.pending[0]['target'].get('kind') == 'wap_address' else 0x100
        return (task is not None and (poll or sleeping)
                and m.u32(task['tcb'] + 0x18) == task['stack_base']
                and m.u32(task['tcb'] + 0x1C) == task['stack_size']
                and task['stack_base'] + reserve <= cpu.reg(13)
                <= task['stack_base'] + task['stack_size'])

    @staticmethod
    def _identity(target):
        return target['identity']

    def maybe_start(self):
        if (self.active or not self.pending
                or not self.enabled and not self.pending[0].get('refresh_only')
                or not self._safe_boundary()):
            return False
        self._validate_code()
        target = focused_text_target(self.machine)
        # Original E7FE7E increments a three-bit allocation lock depth modulo
        # eight. Preserve a saturated owner's pin and wait without dequeuing.
        if target is not None and target.get('kind') == 'wap_address':
            if (target['lock_depth'] == 7 or int.from_bytes(
                    self.machine.read(self.WAP_TIMER_COUNT, 2), 'little') >= 15):
                return False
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
        self.active = dict(work, phase=6 if work.get('refresh_only') else 0, origin_cpu=self.cpu.snapshot(),
                           origin_tcb=self.machine.u32(0x25D4), return_pc=self.cpu.reg(15),
                           gate_depth=self.machine.irq.gate_depth,
                           frame=frame, old_frame=old)
        self.active['last_phase'] = 7 if target.get('kind') == 'wap_address' else 3
        self.return_hook = self.machine._code_hook(self._returned, self.active['return_pc'])
        encoded = (chr(work['codepoint']).encode('utf-8')
                   if target.get('kind') == 'wap_address'
                   else self.encode(chr(work['codepoint']), target['encoding_is_numeric']))
        self.active['encoded'] = encoded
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
        if work['target'].get('kind') == 'wap_address':
            return self._call_wap_phase()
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

    def _call_wap_phase(self):
        work = self.active
        target = focused_text_target(self.machine)
        if target is None or self._identity(target) != self._identity(work['target']):
            raise Trap('OT715 direct typing WAP owner changed before its native call')
        phase, frame = work['phase'], work['frame']
        for register in (0, 1, 2, 3): self.cpu.set_reg(register, 0)
        self.cpu.set_reg(0, target['id'])
        if phase == 0:
            pc = self.WAP_LOCK
        elif phase == 1:
            # EADCD6 unpacks big-endian UTF-8 bytes from an event's word;
            # it does not convert a Unicode code point to UTF-8.
            event = b'\x02\0\0\0' + int.from_bytes(work['encoded'], 'big').to_bytes(4, 'little')
            self.machine.write(frame, event)
            self.cpu.set_reg(0, target['widget'])
            self.cpu.set_reg(1, target['widget'] + 80)
            self.cpu.set_reg(2, frame)
            pc = self.WAP_VALIDATE
        elif phase == 2 and work['validation_result'] == 0 and target['characters'] < target['max_characters']:
            # Original EAD7B6's fifth argument is the native insert mode.
            insert = int(bool(self.machine.u32(target['widget'] + 72)))
            self.machine.write(frame, insert.to_bytes(4, 'little') + work['encoded'].ljust(4, b'\0'))
            self.cpu.set_reg(0, target['widget'])
            self.cpu.set_reg(1, target['buffer'] + target['cursor'])
            self.cpu.set_reg(2, frame + 4)
            self.cpu.set_reg(3, 1)
            work['insert_called'] = True
            pc = self.WAP_INSERT
        elif phase == 3 and work['insert_result'] == 0:
            self.cpu.set_reg(0, target['widget'])
            self.cpu.set_reg(1, 1)
            pc = self.WAP_CURSOR
        elif phase == 4:
            pc = self.WAP_UNLOCK
        elif phase == 6 and (work.get('refresh_only') or not self.pending
                            or self._identity(self.pending[0]['target']) != self._identity(target)):
            # The original timer API preserves/reorders the handset's timer
            # list and wakes its WAP task. Native layout includes deep font
            # measurement, so schedule that original no-argument routine on
            # the worker's own large stack before it draws the dirty view.
            # One wake per drained batch avoids one timer slot per letter.
            self.cpu.set_reg(0, 1)
            self.cpu.set_reg(1, self.WAP_LAYOUT | 1)
            work['timer_called'] = True
            pc = self.WAP_TIMER
        elif phase == 7 and work.get('timer_result'):
            self.cpu.set_reg(0, 3)
            pc = self.WAP_REDRAW
        else:
            pc = self.WAP_NOOP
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
        if work['target'].get('kind') == 'wap_address':
            if work['phase'] == 1:
                work['validation_result'] = self.cpu.reg(0)
                work['insert_result'] = work['validation_result'] or 2
            elif work['phase'] == 2 and work.get('insert_called'):
                work['insert_result'] = 0 if self.cpu.reg(0) == 1 else self.cpu.reg(0) or 2
            elif work['phase'] == 6 and work.get('timer_called'):
                work['timer_result'] = self.cpu.reg(0)
        elif work['phase'] == 1:
            work['insert_result'] = self.cpu.reg(0)
        if work['phase'] < work['last_phase']:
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
        if work.get('timer_called') and not work['timer_result']:
            retries = work.get('refresh_retries', 0) + 1
            if retries <= self.MAX_REFRESH_RETRIES:
                self.pending.appendleft(dict(codepoint=work['codepoint'], target=work['target'],
                                             refresh_only=True, refresh_retries=retries,
                                             insert_result=work['insert_result']))
                self.counts['refresh_retry'] += 1
                self.active = self.saved = None
                self.machine.trace('keypad', 'native_text_refresh_retry', codepoint=work['codepoint'],
                                   retries=retries, reason='original WAP timer list refused booking')
                return
            # The native text is already committed; never repeat insertion or
            # fabricate a successful timer. Report the bounded refresh refusal.
            work['insert_result'] = 3
            self.counts['refresh_failed'] += 1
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
        if any(work.get('refresh_only') for work in self.pending):
            raise ValueError('Finish the native browser redraw before saving')
        self.cancel_pending()  # Host keystrokes are not resumable handset state.

    def snapshot(self):
        return dict(enabled=self.enabled, supported=self.supported, pending=len(self.pending),
                    active=self.active is not None, counts=dict(self.counts), recent=list(self.recent),
                    mechanism='original text/view APIs; WAP UTF-8 insertion, layout and native worker redraw',
                    scope='opt-in host input compatibility; physical keypad and RTOS remain native')

    def close(self):
        self.cancel_pending()
        self.pending.clear()
        if self.return_hook is not None:
            self.machine.uc.hook_del(self.return_hook)
            self.return_hook = None
