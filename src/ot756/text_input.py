"""Opt-in host characters through the original OT756 basic-editor APIs.

Explicit host input compatibility, not an extra physical keypad. Calls run
at the GUI task's completed original receive join, with its real task-owned
frame and output preserved; this join need not have blocked in a wait. An idle
GUI can receive an original one-shot timer message, produced on another proved
task's completed receive or the URL editor's proved NOR read continuation.
Editor APIs still run on the GUI's larger stack.
Browser text uses the original queued-character producer; its own native
worker consumes and renders accepted guest-owned events. Custom editor mode
ownership remains separate.
The Window calls after_run() after each ordinary Machine.run(1). Private
host-only stop tokens use the existing Machine.run stop handoff; the core
needs no new pending consumer, instance field or graph schema.
"""
from collections import Counter, deque
from hashlib import sha256
from weakref import WeakKeyDictionary, ref

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CP_REG
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.savestates import CP15, export_context
from .gui_wake import (GUI_ENTRY, GUI_TIMER, GUI_TIMER_ARGS, GUI_TIMER_RECEIPTS, WAKE_CODE,
                       COPIED_TIMER_CODE, blocked_gui, timer_packet)
from .nor_byte_tail import (ENTRY as NOR_TASK_ENTRY, STACK_BASE as NOR_STACK,
                            STACK_SIZE as NOR_STACK_SIZE)
from .text_targets import (_ram, focused_text_target, BROWSER_PRIORITY_QUEUE,
                           BROWSER_DISPATCH_BUSY)

POLICY = 'ot756-host-original-editor-and-browser-input-v2'
BROWSER_POST = 0x03EC2710
BROWSER_PUMP = 0x03E6E424
BROWSER_REQUEST_COUNT = 0x03392BA8
BROWSER_EVENT_QUEUE = 0x03396DBC
BROWSER_PUMP_DISABLED, BROWSER_PUMP_ENABLED, BROWSER_CALLBACK_BUSY = 0x032FC08A, 0x032FBF10, 0x032FC0FD
IMAGE_SHA256 = 'fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880'
COMMIT, INSERT, REFRESH = 0x03E60E76, 0x03E62D4E, 0x03DF4A24
BOUNDARY = 0x0001B930
URL_NOR_RETURN = 0x00013AAE
URL_NOR_CALLER = 0x03B6DBA1
URL_NOR_CALLSITE = (0x03B6DB94, 0x03B6DBA4)
URL_NOR_WRAPPER = (0x00013A9C, 0x00FD2FF8, 0x1C)
TCB_CURRENT, NATIVE_DEPTH = 0x2D30, 0x2D35
# Half-open original spans include literal pools and complete primary paths.
# Selected descriptor, editor, receive, and timer paths are checked again before
# each borrow. Native execution and acceptance limits are documented separately.
CODE = ((0x03DF3FC6, 0x03DF46E8), (0x03DF4A24, 0x03DF4A5A),
        (0x03E3D584, 0x03E3D6AC), (0x03AEEF7C, 0x03AEEF8C), (0x03B848A8, 0x03B848B8),
        (0x03B80278, 0x03B802F4),
        (0x03E60CF8, 0x03E6393A), (0x03E3DE44, 0x03E3E238),
        (0x03E511D0, 0x03E527C0), (0x03E418B0, 0x03E43CAA),
        (0x03E453A4, 0x03E45C68), (0x03E4C018, 0x03E4C050),
        (0x03E4E438, 0x03E4EEB8))
# Original browser character producer and native worker/focus/heap consumers.
BROWSER_CODE = ((0x03E6E424,0x03E6E4D4),(0x03EC2630,0x03EC2980),
    (0x03ECBA74,0x03ECBFC0),(0x03EB779C,0x03EB77D8),
    (0x03EB7E20,0x03EB7E4C),(0x03EBFC18,0x03EBFC68),
    (0x03F2A3F4,0x03F2A6A8),(0x03F2A910,0x03F2A9C0),(0x03EF840C,0x03EF8808),(0x03EB7FA8,0x03EB8580),(0x03EC636C,0x03EC637C),
    (0x03F291F8,0x03F29208),(0x03F02214,0x03F029A8),
    (0x03F04F20,0x03F05800),(0x03F2F918,0x03F30500),(0x03EFE5C0,0x03EFE8DC),
    (0x03F0FC74,0x03F0FCA0),(0x03E876D0,0x03E87748),
    (0x03E89A86,0x03E89ABA),(0x03F27214,0x03F27218),(0x03F4B48C,0x03F4B4D0),
    (0x03FBF238,0x03FBF260),(0x03F7D0B8,0x03F7D0DC),
    (0x03DFD7C8,0x03DFD808),(0x03E3ECDA,0x03E3ECEC),
    (0x03D5FB58,0x03D5FC0E))
# Complete copied receive and timer implementations, including literal pools.
COPIED_CODE = ((0x1B838, 0xFDAD94, 0x128), COPIED_TIMER_CODE)
_owners = WeakKeyDictionary()  # Weak values too: no Machine/adapter retention cycle.
_borrowed = WeakKeyDictionary()  # Present from actual borrow until full native restoration.
_unfinished = WeakKeyDictionary()  # A discarded borrowed CPU can never be saved.


def _typing_owner(machine):
    owner = _owners.get(machine)
    return None if owner is None else owner()


def pending_input_progress(machine):
    """Read host typing progress without cancelling input or touching guest state."""
    owner = _typing_owner(machine)
    if owner is None:
        return None
    posted = getattr(owner, 'browser_outstanding', None) is not None
    if not (owner.busy or owner.pending or posted):
        return None
    return dict(completed=owner.counts['completed'], queued=owner.counts['queued'],
                browser_event_pending=posted)


def before_save(machine):
    """Stateless save preflight; invoke before any graph/filesystem mutation."""
    if machine in _unfinished:
        raise ValueError('Reboot the phone before saving after interrupted native typing.')
    if machine in _borrowed:
        raise ValueError('Finish the native direct-typing callback before saving')
    owner = _typing_owner(machine)
    if owner is not None and owner.busy:
        raise ValueError('Finish the native direct-typing callback before saving')
    if owner is not None:
        owner.cancel_pending()  # Idle host keystrokes never enter a saved guest graph.


def _architecture(cpu, saved=None):
    # One-argument export inspects a private saved context. Do not restore
    # banks transiently just to observe them, including during failure proof.
    result = export_context(cpu.save() if saved is None else saved)
    result['cp15'] = {name: cpu.uc.reg_read(UC_ARM_REG_CP_REG, register)
                      for name, register in CP15.items()}
    return result


class NativeTextInput:
    MAX_PENDING, FRAME_SIZE, STACK_RESERVE = 256, 8, 0x1000
    WAKE_STACK_RESERVE = 0x200
    MAX_CALL_OPPORTUNITIES = 4096  # Host liveness bound, not a guest timer.
    drive_browser_dispatch = False  # Campaign drivers may supervise delivery by wall time.
    wake_browser_from_nor = False

    def __init__(self, machine):
        if machine in _unfinished or machine in _borrowed:
            raise ValueError('Reboot the phone before typing again.')
        existing = _owners.get(machine)
        if existing is not None and existing() is not None:
            raise ValueError('OT756 already has a host typing owner')
        self.machine, self.cpu = machine, machine.cpu
        self.enabled = False
        self.pending = deque()
        self.active = self.saved = self.return_hook = None
        self.guard_hook = self.wake_pending = self.browser_outstanding = None
        self.counts, self.recent = Counter(), deque(maxlen=32)
        self._begin_token, self._return_token = object(), object()
        self._handoff = None
        self.firmware = machine.firmware
        raw = self.image = machine.firmware.data
        self.supported = (type(self.firmware) is FirmwareImage
                          and type(raw) is bytes and raw is self.firmware.file_data
                          and len(raw) == 0x1000000
                          and sha256(raw).hexdigest() == IMAGE_SHA256)
        self.code = (tuple((a, raw[a - 0x03000000:b - 0x03000000]) for a, b in CODE + WAKE_CODE + BROWSER_CODE)
                     + tuple((a, raw[offset:offset+size]) for a, offset, size in COPIED_CODE))
        self.boundary_hook = machine.uc.hook_add(UC_HOOK_CODE, self._boundary,
                                                begin=BOUNDARY, end=BOUNDARY)
        self.url_wake_hook = machine.uc.hook_add(UC_HOOK_CODE, self._boundary,
                                                begin=URL_NOR_RETURN, end=URL_NOR_RETURN)
        _owners[machine] = ref(self)

    @property
    def busy(self):
        return self.active is not None or self._handoff is not None

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('OT756 direct typing selection must be boolean')
        self.enabled = enabled
        if not enabled:
            self.cancel_pending()

    @staticmethod
    def encode(character, numeric=False):
        return character.encode('ascii') if numeric else b'\x80' + ord(character).to_bytes(2, 'big')

    @staticmethod
    def encode_browser(character):
        raw = character.encode('utf-8')
        return (2).to_bytes(4,'little') + int.from_bytes(raw,'big').to_bytes(4,'little')

    def queue_text(self, text):
        if type(text) is not str:
            raise TypeError('OT756 host text must be a string')
        target = focused_text_target(self.machine) if self.supported and self.enabled else None
        accepted, rejected = [], []
        for character in text:
            point = ord(character)
            reason = None
            if not self.enabled: reason = 'Direct typing is disabled'
            elif not self.supported: reason = 'Unsupported original image'
            elif not character.isprintable() or point > 0xFFFF or 0xD800 <= point <= 0xDFFF:
                reason = 'Use printable BMP characters'
            elif target is None: reason = 'Open a supported native editor first'
            elif target.get('read_only',False): reason = 'The native browser field is read-only'
            elif target['encoding_is_numeric'] and character not in target['native_numeric_characters']:
                reason = 'Character is outside this native number mode'
            elif len(self.pending) >= self.MAX_PENDING: reason = 'Host text queue is full'
            if reason:
                self.counts['rejected'] += 1
                rejected.append(dict(codepoint=point, reason=reason))
            else:
                self.pending.append(dict(codepoint=point, target=dict(target)))
                self.counts['queued'] += 1
                accepted.append(point)
        result = dict(accepted=accepted, rejected=rejected)
        self.machine.trace('keypad', 'host_text', **result)
        return result

    def cancel_pending(self):
        count = len(self.pending)
        self.pending.clear()
        self.browser_outstanding = None  # An accepted native browser event remains guest-owned.
        self.wake_pending = None  # A genuine native timer may still retire normally.
        self.counts['cancelled'] += count
        return count

    def _validate_code(self):
        if (not self.supported or self.machine.firmware is not self.firmware
                or self.firmware.data is not self.image or self.firmware.file_data is not self.image
                or any(self.machine.read(a, len(data)) != data for a, data in self.code)):
            raise Trap('OT756 host typing original code/table identity changed')

    def _read(self, address, size, alignment=1):
        _ram(self.machine, address, size, alignment)
        value = self.machine.read(address, size)
        if len(value) != size:
            raise ValueError('Short native receive extent')
        return value

    def _integer(self, address, size):
        return int.from_bytes(self._read(address, size), 'little')

    def _blocked_gui(self, pool, count, stride):
        return blocked_gui(lambda a, n: self._read(a, n, n if n < 4 else 4),
                           self.machine.read(0x03B848A8, 0x10), pool, count, stride)

    def _safe_boundary(self):
        m, cpu = self.machine, self.cpu
        pc = cpu.reg(15)
        from .native_at import borrowed as at_borrowed
        from .file_transfer import borrowed as file_borrowed
        if (file_borrowed(m) or at_borrowed(m) or not self.supported or m.remapped is not True or m.halted is not None
                or cpu.cpsr & 0x3F != 0x33 or pc not in (BOUNDARY, URL_NOR_RETURN)
                or m.device_transaction is not None or m.pending is not None
                or self._integer(NATIVE_DEPTH, 1) != 0
                or self._integer(0x2D34, 1) != 0 or m.board.interrupts.depth != 0):
            return None
        tcb, sp = self._integer(TCB_CURRENT, 4), cpu.reg(13)
        pool, count, stride = (self._integer(a, 4) for a in (0x660, 0x664, 0x668))
        if (pool != 0x1A3C or count != 50 or stride != 0x40
                or not pool <= tcb < pool+count*stride or (tcb-pool) % stride or sp & 3):
            return None
        tcb_bytes = self._read(tcb, 0x40, 4)
        base = int.from_bytes(tcb_bytes[0x18:0x1C], 'little')
        size = int.from_bytes(tcb_bytes[0x1C:0x20], 'little')
        if not 0 < size <= 0x100000:
            return None
        if pc == URL_NOR_RETURN:
            return self._url_nor_wake(tcb, sp, base, size, pool, count, stride)
        gui_task = self._integer(base, 4) == GUI_ENTRY
        reserve = self.STACK_RESERVE if gui_task else self.WAKE_STACK_RESERVE
        if (base+reserve > sp
                or sp+32 > base+size):
            return None
        self._read(base, size, 4)
        gui = None
        if not gui_task:
            if getattr(self, 'wake_pending', None) is not None:
                return None  # One actual native timer is sufficient; never flood the GUI.
            if any(self._integer(a, 2) != 0xFFFF for a in GUI_TIMER_RECEIPTS):
                return None
            gui = self._blocked_gui(pool, count, stride)
            if gui is None or gui['tcb'] == tcb:
                return None
        self._read(sp-reserve, reserve+32, 4)
        from .machine import COPY_RANGES
        if any(sp-reserve < a+n and a < sp+32 for a, _, n in COPY_RANGES):
            return None
        frame = self._read(sp, 32, 4)
        r4, output = cpu.reg(4), cpu.reg(7)
        descriptor = m.read(0x03B848A8, 0x10)
        bound = int.from_bytes(descriptor[:2], 'little')
        channel_base = int.from_bytes(descriptor[8:12], 'little')
        delta = r4-channel_base
        if (delta < 0 or delta % 0x28 or delta//0x28 > bound
                or int.from_bytes(frame[:4], 'little') != output
                or int.from_bytes(frame[8:12], 'little') != r4+0x0C):
            return None
        self._read(r4, 0x28, 4)
        native_output = self._read(output, 12, 4)
        if (native_output[0] not in (0, 1, 2)
                or not (output+12 <= sp-reserve or output >= sp+32)):
            return None
        packet = (timer_packet(lambda a, n: self._read(a, n, min(n, 4)), native_output,
                               sp-reserve, sp+32) if gui_task else None)
        return dict(tcb=tcb, sp=sp, base=base, size=size, frame=frame,
                    output=output, native_output=native_output, reserve=reserve,
                    kind='editor' if gui_task else 'gui_wake', gui=gui,
                    timer_packet=packet)

    def _url_nor_wake(self, tcb, sp, base, size, pool, count, stride):
        # A completed original NOR read gives the timer producer a short
        # workspace. The GUI still owns insertion and drawing.
        if not self.pending or getattr(self, 'wake_pending', None) is not None:
            return None
        requested = self.pending[0]['target']
        url_editor = (requested.get('kind'), requested.get('view'), requested['id']) == ('native_editor', 346, 109)
        inline_browser = self.wake_browser_from_nor and (requested.get('kind'), requested.get('view')) == (
            'native_browser', 1)
        if not (url_editor or inline_browser):
            return None
        m = self.machine
        if ((base, size) != (NOR_STACK, NOR_STACK_SIZE)
                or self._integer(base, 4) != NOR_TASK_ENTRY
                or self.cpu.reg(14) != URL_NOR_RETURN | 1
                or base + self.WAKE_STACK_RESERVE > sp or sp + 8 > base + size
                or m.flash.mode != 'array' or m.flash.pending is not None or m.flash.phase is not None
                or any(self._integer(a, 2) != 0xFFFF for a in GUI_TIMER_RECEIPTS)):
            return None
        if not self._url_nor_code_matches():
            return None
        frame = self._read(sp, 8, 4)
        if int.from_bytes(frame[4:], 'little') != URL_NOR_CALLER:
            return None
        gui = self._blocked_gui(pool, count, stride)
        if gui is None or gui['tcb'] == tcb:
            return None
        self._read(sp - self.WAKE_STACK_RESERVE, self.WAKE_STACK_RESERVE, 4)
        return dict(tcb=tcb, sp=sp, base=base, size=size, frame=frame, output=None,
                    reserve=self.WAKE_STACK_RESERVE, kind='gui_wake', gui=gui,
                    timer_packet=None)

    def _url_nor_code_matches(self):
        address, offset, extent = URL_NOR_WRAPPER
        start, end = URL_NOR_CALLSITE
        raw_base = 0x03000000
        return (self.machine.read(address, extent) == self.image[offset:offset + extent]
                and self.machine.read(start, end - start) == self.image[start - raw_base:end - raw_base])

    def _retained_owner(self, owner):
        """Reprove the interrupted task and its frame without the API registers."""
        m = self.machine
        if (self._integer(TCB_CURRENT, 4) != owner['tcb']
                or self._integer(NATIVE_DEPTH, 1) != 0
                or self._integer(0x2D34, 1) != 0
                or m.board.interrupts.depth != 0
                or self._integer(owner['tcb']+0x18, 4) != owner['base']
                or self._integer(owner['tcb']+0x1C, 4) != owner['size']
                or self._read(owner['sp'], len(owner['frame']), 4) != owner['frame']
                or (owner['output'] is not None
                    and self._read(owner['output'], 12, 4) != owner['native_output'])):
            raise Trap('OT756 native owner/frame/output changed during input')
        if owner['output'] is None and not self._url_nor_code_matches():
            self._fail_active('OT756 original URL NOR continuation changed during input; reboot required')
        packet = owner['timer_packet']
        if (packet is not None
                and self._read(packet['address'], 24, 4) != packet['signature']):
            self._fail_active('OT756 native GUI receipt packet changed during input; reboot required')

    def _can_advance_input(self):
        event = getattr(self, 'browser_outstanding', None)
        if event is None:
            return bool(self.pending)
        if not self.drive_browser_dispatch or event.get('pump_called'):
            return False
        return (self._integer(BROWSER_PRIORITY_QUEUE, 2) == 1
                and self._read(BROWSER_PRIORITY_QUEUE + 4, 8, 4) == self.encode_browser(chr(event['codepoint']))
                and self._integer(BROWSER_REQUEST_COUNT, 2) == 0
                and self._integer(BROWSER_EVENT_QUEUE, 2) == 0
                and self._integer(BROWSER_DISPATCH_BUSY, 4) == 0
                and self._integer(BROWSER_PUMP_DISABLED, 1) == 0
                and self._integer(BROWSER_PUMP_ENABLED, 1) == 1
                and self._integer(BROWSER_CALLBACK_BUSY, 1) == 0)

    def _admitted_target(self):
        target = focused_text_target(self.machine)
        if target is None:
            return None  # A transient unbound redraw must run to completion.
        waiting = getattr(self, 'browser_outstanding', None)
        identity = self.pending[0]['target']['identity'] if waiting is None else waiting['identity']
        if target['identity'] != identity:
            self.counts['discarded_context'] += self.cancel_pending()
            return None
        if target.get('kind') != 'native_browser':
            return target if waiting is None else None
        if target['read_only']:
            self.counts['native_rejected'] += self.cancel_pending()
            return None
        if (target['lock_depth'] != 0 or self._integer(BROWSER_DISPATCH_BUSY, 4) != 0
                or (waiting is None and self._integer(BROWSER_PRIORITY_QUEUE, 2) != 0)):
            return None
        return target

    def _boundary(self, uc, address, size, data):
        if self.active or not self.enabled or size != 2:
            return
        if self.machine.pending is not None:
            return  # Never overwrite an already selected IRQ/HLE/stop.
        try:
            if not self._can_advance_input():
                return
            owner = self._safe_boundary()
            if owner is None:
                return
            if owner['timer_packet'] is not None and owner['timer_packet']['matched']:
                self.wake_pending = None
                return  # A real native GUI animation receipt keeps its handler.
            # A declined handoff would resume at this same instruction. Let it
            # execute when the native editor is temporarily unavailable.
            if self._admitted_target() is None:
                return
        except (ValueError, OverflowError):
            return
        self._handoff = 'begin'
        self.machine.pending = ('stop', self._begin_token)
        uc.emu_stop()

    def begin(self):
        """Called after normal Machine.run epoch, with its pending cleared."""
        if self.active or not self.enabled:
            return False
        try:
            if not self._can_advance_input():
                return False
            owner = self._safe_boundary()
        except (ValueError, OverflowError):
            return False
        if owner is None:
            return False
        if owner['timer_packet'] is not None and owner['timer_packet']['matched']:
            self.wake_pending = None
            return False
        self._validate_code()
        target = self._admitted_target()
        if target is None:
            return False
        waiting = getattr(self, 'browser_outstanding', None)
        work = self.pending[0] if waiting is None else waiting
        browser = target.get('kind') == 'native_browser'
        wake_timer_id = (None if owner['timer_packet'] is None
                         else owner['timer_packet']['timer_id'])
        kind = owner['kind']
        if kind == 'editor':
            if waiting is None:
                self.pending.popleft()
            else:
                kind = 'browser_pump'
                waiting['pump_called'] = True
            self.wake_pending = None  # Protection comes from the actual native packet.
        frame = owner['sp'] - self.FRAME_SIZE
        _ram(self.machine, frame, self.FRAME_SIZE, 4)
        for key, extent in (('widget', 0xA0), ('buffer', target.get('allocated_bytes',target['capacity'])),
                            ('state', 8), ('header', 4), ('context', 4),
                            ('root', 4), ('view_state', 36)):
            address = target[key]
            if address < owner['sp']+32 and owner['sp']-owner['reserve'] < address+extent:
                raise Trap('OT756 editor input/output overlaps native call workspace')
        if browser and any(address<owner['sp']+32 and owner['sp']-owner['reserve']<address+extent
                           for address,extent in target['owned_extents']):
            raise Trap('OT756 browser ownership overlaps native call workspace')
        old = self.machine.read(frame, self.FRAME_SIZE)
        if kind == 'browser_pump':
            encoded = bytes(self.FRAME_SIZE)
        elif kind == 'gui_wake':
            encoded = GUI_TIMER_ARGS[4].to_bytes(4, 'little')
        else:
            character = chr(work['codepoint'])
            encoded = self.encode_browser(character) if browser else self.encode(character, target['encoding_is_numeric'])
        saved = self.cpu.save()
        origin = _architecture(self.cpu, saved)
        self.return_hook = self.machine.uc.hook_add(UC_HOOK_CODE, self._returned,
                                                   begin=BOUNDARY, end=BOUNDARY)
        self.saved = saved
        self.active = dict(work, target=dict(target), kind=kind, owner=owner, frame=frame, old_frame=old,
                           wake_timer_id=wake_timer_id,
                           encoded=encoded, phase=0, origin=origin,
                           started_quanta=self.machine.quanta,
                           started_irqs=self.machine.irq_entries)
        _borrowed[self.machine] = 'native editor call has not returned and restored'
        if kind == 'editor' and browser:
            self.guard_hook = self.machine.uc.hook_add(UC_HOOK_CODE,self._browser_post_guard)
        elif kind == 'gui_wake':
            self.guard_hook = self.machine.uc.hook_add(UC_HOOK_CODE, self._wake_guard)
        self.machine.write(frame, encoded.ljust(self.FRAME_SIZE, b'\0'))
        self.cpu.set_reg(13, frame)
        self._call_phase()
        return True

    def _call_phase(self):
        work = self.active
        if work['kind'] == 'gui_wake':
            # Subtype1/code3 has no app callback when its fresh timer ID
            # matches none of the three native GUI animation receipts.
            for register, value in enumerate(GUI_TIMER_ARGS[:4]):
                self.cpu.set_reg(register, value)
            pc = GUI_TIMER
        elif work['kind'] == 'browser_pump':
            pc = BROWSER_PUMP
        elif work['target'].get('kind') == 'native_browser':
            for register,value in enumerate((2,int.from_bytes(work['encoded'][4:8],'little'),0,0)):
                self.cpu.set_reg(register,value)
            pc = BROWSER_POST
        elif work['phase'] == 1:
            self.cpu.set_reg(0, work['target']['id'])
            self.cpu.set_reg(1, len(work['encoded']))
            self.cpu.set_reg(2, work['frame'])
            pc = INSERT
        elif work['phase'] == 3:
            for register in range(4): self.cpu.set_reg(register, 0)
            pc = REFRESH
        else:
            self.cpu.set_reg(0, work['target']['id'])
            pc = COMMIT
        self.cpu.set_reg(14, BOUNDARY | 1)
        self.cpu.branch(pc | 1)

    def _fail_active(self, reason):
        _unfinished[self.machine] = reason
        self.machine.halted = reason
        for hook in (self.return_hook, self.boundary_hook, getattr(self, 'url_wake_hook', None),
                     getattr(self, 'guard_hook', None)):
            if hook is not None:
                self.machine.uc.hook_del(hook)
        self.return_hook = self.boundary_hook = self.url_wake_hook = self.guard_hook = None
        raise Trap(reason)

    def _wake_guard(self, uc, address, size, data):
        """Only installed during the small native timer producer call.

        A natural wake is allowed, but executing the GUI while its producer
        CPU is still borrowed is not. Fail before the first such instruction;
        never suppress an IRQ, change a task flag, or pretend the call returned.
        """
        work = self.active
        if work is None or work['kind'] != 'gui_wake':
            return
        owner = work['owner']
        current = self._integer(TCB_CURRENT, 4)
        if current == owner['gui']['tcb']:
            self._fail_active('OT756 GUI scheduled before native wake producer restored; reboot required')
        # Original B80F12 publishes the incoming TCB before B69FCC loads its
        # stack. Only these pinned transition instructions still use old SP.
        switching_stack = (0x03B80F14 <= address < 0x03B80F26
                           or 0x03B69FC0 <= address < 0x03B69FD0)
        if (current == owner['tcb'] and self.cpu.cpsr & 0x1F == 0x13
                and self._integer(NATIVE_DEPTH, 1) == 0 and not switching_stack):
            if not owner['sp']-owner['reserve'] <= self.cpu.reg(13) <= work['frame']:
                self._fail_active('OT756 native GUI wake exceeded its owned stack workspace; reboot required')

    def _browser_post_guard(self,uc,address,size,data):
        """Preserve the original queue producer's single native transaction.

        No consumer or foreign queue producer may execute between publication
        of its native count and payload. Unexpected scheduling fails before
        that instruction; no IRQ/task/queue result is suppressed or supplied.
        """
        work=self.active
        if work is None:return
        owner=work['owner'];current=self._integer(TCB_CURRENT,4)
        foreign=current!=owner['tcb'] or self._integer(NATIVE_DEPTH,1)!=0
        consuming=(0x03EC27EC<=address<0x03EC2970 or 0x03EC2688<=address<0x03EC2710)
        if consuming or (0x03EC2740<=address<0x03EC27EC and foreign):
            self._fail_active('OT756 browser queue consumer/foreign producer entered before CPU restoration; reboot required')
        if (current==owner['tcb'] and self.cpu.cpsr&0x1F==0x13
                and self._integer(NATIVE_DEPTH,1)==0
                and not (0x03B80F14<=address<0x03B80F26 or 0x03B69FC0<=address<0x03B69FD0)):
            if not owner['sp']-owner['reserve']<=self.cpu.reg(13)<=work['frame']:
                self._fail_active('OT756 browser producer exceeded its owned stack workspace; reboot required')

    def _observe_browser_delivery(self):
        work=getattr(self,'browser_outstanding',None)
        if work is None or self.busy:return
        if (self._integer(BROWSER_DISPATCH_BUSY,4)!=0
                or self._integer(BROWSER_PRIORITY_QUEUE,2)!=0):return
        target=focused_text_target(self.machine)
        if target is None:return  # A transient native redraw is not another field.
        same=target['identity']==work['identity']
        matched=same and target['content']==work['expected'] and target['cursor']==work['cursor']
        self.counts['browser_consumed']+=1
        if matched:self.counts['completed']+=1
        else:
            self.counts['native_rejected' if same else 'discarded_context']+=1
            self.cancel_pending()  # Never duplicate a native-consumed character.
        self.browser_outstanding=None
        self.recent.append(dict(kind='browser_consumed',codepoint=work['codepoint'],
            native_queue_empty=True,same_field=same,matched_native_insert=matched))

    def _returned(self, uc, address, size, data):
        work = self.active
        if work is None or self.machine.pending is not None:
            return
        if (self.machine.u32(TCB_CURRENT) != work['owner']['tcb']
                or self.cpu.reg(13) != work['frame']):
            # Another task or nested native receive is allowed to retire.
            # It cannot complete this host-owned callback. after_run enforces
            # the separate bounded host liveness limit without faking a return.
            self.counts['other_receive_during_call'] += 1
            return
        if (size != 2 or self.cpu.cpsr & 0x3F != 0x33
                or self._integer(NATIVE_DEPTH, 1) != 0
                or self._integer(0x2D34, 1) != 0
                or self.machine.board.interrupts.depth != 0):
            self._fail_active('OT756 native typing returned with an invalid owned mode/gate')
        self._handoff = 'return'
        self.machine.pending = ('stop', self._return_token)
        uc.emu_stop()

    def after_run(self, result):
        """Consume only this adapter's identity tokens after a normal epoch."""
        if result is self._begin_token:
            if self._handoff != 'begin' or self.machine.pending is not None:
                raise Trap('OT756 host typing start handoff changed')
            self._handoff = None
            self.begin()
            return 'budget_exhausted'
        if result is self._return_token:
            if self._handoff != 'return' or self.machine.pending is not None:
                raise Trap('OT756 host typing return handoff changed')
            self._handoff = None
            self.on_return()
            return 'budget_exhausted'
        self._observe_browser_delivery()
        if (not self.drive_browser_dispatch and getattr(self,'browser_outstanding',None) is not None
                and self.machine.quanta-self.browser_outstanding['started_quanta']>=self.MAX_CALL_OPPORTUNITIES):
            self.counts['browser_delivery_unobserved']+=1
            self.cancel_pending()  # Accepted guest queue bytes are deliberately untouched.
        if (self.active is not None and self.machine.quanta-self.active['started_quanta']
                >= self.MAX_CALL_OPPORTUNITIES):
            self._fail_active('OT756 native typing exceeded its bounded host call opportunities; reboot required')
        return result

    def on_return(self):
        work = self.active
        if (work is None or self.cpu.reg(15) != BOUNDARY
                or self.cpu.cpsr & 0x3F != 0x33
                or self.cpu.reg(13) != work['frame']
                or self.machine.u32(TCB_CURRENT) != work['owner']['tcb']
                or self.machine.read(NATIVE_DEPTH, 1) != b'\0'
                or self.machine.board.interrupts.depth != 0):
            raise Trap('OT756 host text returned on a foreign task/frame/gate')
        self._validate_code()
        self._retained_owner(work['owner'])
        if work['kind'] == 'gui_wake':
            timer_id = self.cpu.reg(0)
            gui = work['owner']['gui']
            if (not 0 <= timer_id < 0xFFFF
                    or self._read(gui['saved'], len(gui['chain']), 4) != gui['chain']
                    or self._integer(gui['tcb']+0x18, 4) != gui['base']
                    or self._integer(gui['tcb']+0x1C, 4) != gui['size']
                    or any(self._integer(a, 2) != 0xFFFF for a in GUI_TIMER_RECEIPTS)):
                self._fail_active('OT756 native GUI wake timer/retained GUI frame changed; reboot required')
            work['native_timer_id'] = timer_id
            awaiting_browser = getattr(self, 'browser_outstanding', None) is not None
            self.wake_pending = timer_id if self.enabled and (self.pending or awaiting_browser) else None
            self._restore_call(work)
            return
        if work['kind'] == 'browser_pump':
            if (work['wake_timer_id'] is not None
                    and any(self._integer(a, 2) == work['wake_timer_id'] for a in GUI_TIMER_RECEIPTS)):
                self._fail_active('OT756 browser pump wake timer ID collided before receipt retirement; reboot required')
            self._restore_call(work)
            return
        target = focused_text_target(self.machine)
        if target is None or target['identity'] != work['target']['identity']:
            raise Trap('OT756 native editor owner changed during host input')
        if work['target'].get('kind') == 'native_browser':
            work['insert_result']=self.cpu.reg(0)
            expected=work['encoded']
            if (work['insert_result']!=0 or self._integer(BROWSER_PRIORITY_QUEUE,2)!=1
                    or self._read(BROWSER_PRIORITY_QUEUE+4,8,4)!=expected):
                self._fail_active('OT756 original browser producer did not book the exact native event; reboot required')
            if (work['wake_timer_id'] is not None and any(self._integer(a,2)==work['wake_timer_id'] for a in GUI_TIMER_RECEIPTS)):
                self._fail_active('OT756 browser GUI wake timer ID collided before receipt retirement; reboot required')
            self._restore_call(work)
            return
        if work['phase'] == 1:
            work['insert_result'] = self.cpu.reg(0)
        if work['phase'] < 3:
            work['phase'] += 1
            self._call_phase()
            return
        if (work['wake_timer_id'] is not None
                and any(self._integer(a, 2) == work['wake_timer_id'] for a in GUI_TIMER_RECEIPTS)):
            self._fail_active('OT756 native GUI wake timer ID collided before receipt retirement; reboot required')
        self._restore_call(work)

    def _restore_call(self, work):
        self.machine.uc.hook_del(self.return_hook)
        self.return_hook = None
        if getattr(self, 'guard_hook', None) is not None:
            self.machine.uc.hook_del(self.guard_hook)
            self.guard_hook = None
        self.machine.write(work['frame'], work['old_frame'])
        self.cpu.restore(self.saved)
        if _architecture(self.cpu) != work['origin']:
            raise Trap('OT756 host text full CPU restoration mismatch')
        row = dict(kind=work['kind'], ticks=self.machine.board.timers.elapsed_ticks,
                   native_call_opportunities=self.machine.quanta-work['started_quanta'],
                   native_irq_entries=self.machine.irq_entries-work['started_irqs'],
                   full_cpu_restored=True)
        if work['owner']['output'] is not None:
            row.update(receive_frame_preserved=True, receive_output_preserved=True)
        else:
            row['nor_read_frame_preserved'] = True
        if work['kind'] == 'gui_wake':
            row['native_timer_id'] = work['native_timer_id']
            self.counts['wake_completed'] += 1
        elif work['kind'] == 'browser_pump':
            self.counts['browser_pumped'] += 1
        elif work['target'].get('kind') == 'native_browser':
            target=work['target'];before=target['content'];cursor=target['cursor']
            raw=chr(work['codepoint']).encode('utf-8')
            row.update(kind='browser_event',codepoint=work['codepoint'],widget=target['id'],
                       result=work['insert_result'],native_event_queued=True)
            self.counts['browser_posted']+=1
            if self.enabled:
                following=before[cursor:].decode('utf-8')
                replaced=(len(following[0].encode('utf-8')) if following and not target['insert_mode'] else 0)
                self.browser_outstanding=dict(codepoint=work['codepoint'],identity=target['identity'],
                    expected=before[:cursor]+raw+before[cursor+replaced:],cursor=cursor+len(raw),
                    started_quanta=self.machine.quanta)
        else:
            row.update(codepoint=work['codepoint'], widget=work['target']['id'],
                       result=work['insert_result'])
            self.counts['completed'] += 1
            if work['insert_result'] != 0: self.counts['native_rejected'] += 1
            if not self.pending:
                self.wake_pending = None
        self.recent.append(row)
        self.active = self.saved = None
        del _borrowed[self.machine]
        self.machine.trace('keypad', 'native_gui_wake_complete' if work['kind'] == 'gui_wake'
                           else 'native_text_complete', **row)

    def before_save(self):
        before_save(self.machine)
        self.cancel_pending()  # Host keystrokes never become archived guest input.

    def close(self, *, disposing=False):
        """Never orphan a borrowed CPU on a machine that may resume.

        Ordinary close refuses an active call and keeps its hooks intact. A
        caller abandoning that machine must use disposal explicitly, which
        makes it terminal and unsaveable; no guessed return or rollback occurs.
        """
        if type(disposing) is not bool:
            raise ValueError('OT756 host typing disposal selection must be boolean')
        if self.busy and not disposing:
            raise ValueError('Native typing is active; finish it or dispose the old machine')
        if self.busy:
            _unfinished[self.machine] = 'native typing discarded before real return'
            if self.machine.halted is None:
                self.machine.halted = 'OT756 native typing interrupted before its real return; reboot required'
        self.cancel_pending()
        for hook in (self.return_hook, self.boundary_hook, getattr(self, 'url_wake_hook', None),
                     getattr(self, 'guard_hook', None)):
            if hook is not None: self.machine.uc.hook_del(hook)
        self.return_hook = self.boundary_hook = self.url_wake_hook = self.guard_hook = None
        owner = _owners.get(self.machine)
        if owner is not None and owner() is self:
            del _owners[self.machine]

    def snapshot(self):
        return dict(policy=POLICY, enabled=self.enabled, supported=self.supported,
                    active=self.active is not None, pending=len(self.pending),
                    counts=dict(self.counts), recent=list(self.recent), browser_supported=True,
                    browser_native_event_outstanding=getattr(self,'browser_outstanding',None) is not None,
                    scope='original basic editor APIs or queued browser UTF8 character; native workers own insertion/render; timer-assisted GUI receive')
