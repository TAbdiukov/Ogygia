"""Passive evidence of original OT-715 UI key consumption; no input HLE."""
from hashlib import sha256

from unicorn import UcError

from phoneemu.errors import Trap


class UIKeyObserver:
    EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
    PC = 0x03DF0E86  # After the original translated-key STRB.
    UI_ENTRY = 0x03DF07DD
    CALLER_RETURN = 0x03DC3921
    CURRENT_TASK = 0x25D4
    KEY_CACHE = 0x030AB0B0
    PRESS_EVENT = 0x1680
    MILESTONE = 'MILESTONE_FIRST_UI_KEY_EVENT'
    KEYS = {18: ('select', 13), 13: ('down', 17)}
    # Consumer, event/key translators and literal pool; native UI receiver;
    # event-kind and logical-key tables. Expected bytes come from the user's
    # exact external image, never a compiled copy of the decompiler output.
    RANGES = ((0x03DF0D70, 0x03DF0EE4),
              (0x03DC3744, 0x03DC3974),
              (0x03E00040, 0x03E00092))

    def __init__(self, machine):
        self.machine = machine
        image = machine.firmware.data
        self.supported_image = (len(image) == 0x600000 and
                                machine.firmware.sha256 == self.EXPECTED_SHA256 and
                                sha256(image).hexdigest() == self.EXPECTED_SHA256)
        self.code = [(start, image[start - 0x03A00000:end - 0x03A00000])
                     for start, end in self.RANGES] if self.supported_image else []
        self.consumed_presses = 0
        self.by_key = {name: 0 for name, _ in self.KEYS.values()}
        self.unmatched = {}
        self.last = None
        self.hook = machine._code_hook(self._observe, self.PC) if self.supported_image else None

    def _unmatched(self, reason):
        count = self.unmatched.get(reason, 0) + 1
        self.unmatched[reason] = count
        if count == 1:
            self.machine.trace('keypad', 'ui_key_unmatched', reason=reason,
                               **self.machine.context())

    def _evidence(self, address):
        machine, cpu = self.machine, self.machine.cpu
        if address != self.PC or cpu.reg(15) != self.PC or cpu.cpsr & 0x3F != 0x33:
            return None, 'cpu_context'
        current = machine.u32(self.CURRENT_TASK)
        task = next((task for task in machine.tasks
                     if task['tcb'] == current and task['entry'] == self.UI_ENTRY
                     and task['handle'] == 7), None)
        if task is None or not 0x1000 <= current <= 0x5FFE0 or current & 3:
            return None, 'task_context'
        base, length = task['stack_base'], task['stack_size']
        sp = cpu.reg(13)
        if (not 0x03000000 <= base < base + length <= 0x03200000 or
                sp & 3 or not base + 4 <= sp <= base + length - 0x20 or
                machine.u32(current + 0x18) != base or
                machine.u32(current + 0x1C) != length or
                machine.u32(base) != self.UI_ENTRY or
                machine.u32(sp + 0x1C) != self.CALLER_RETURN):
            return None, 'native_stack'
        packet = machine.u32(sp + 8)
        if packet & 3 or not 0x03000000 <= packet <= 0x031FFFEC:
            return None, 'packet_address'
        data = machine.read(packet, 20)
        if (int.from_bytes(data[6:8], 'little') != 20 or
                int.from_bytes(data[12:16], 'little') != self.PRESS_EVENT or data[17] != 8):
            return None, 'packet_kind'
        logical = data[16]
        if logical not in self.KEYS:
            return None, 'unobserved_key'
        key, translated = self.KEYS[logical]
        if (cpu.reg(4) != 1 or cpu.reg(6) != self.KEY_CACHE or
                cpu.reg(0) != translated or machine.read(self.KEY_CACHE, 1)[0] != translated):
            return None, 'native_translation'
        if any(machine.read(start, len(expected)) != expected for start, expected in self.code):
            return None, 'changed_original_code'
        return dict(key=key, logical_key=logical, translated_key=translated,
                    event_id=self.PRESS_EVENT, packet=packet, task=current,
                    task_handle=7, evidence='original UI task translated and stored native press'), None

    def _observe(self, uc, address, size, data):
        if self.hook is None or not self.supported_image:
            return
        try:
            evidence, reason = self._evidence(address)
        except (UcError, Trap):
            evidence, reason = None, 'unreadable_context'
        if evidence is None:
            self._unmatched(reason)
            return
        self.consumed_presses += 1
        self.by_key[evidence['key']] += 1
        self.last = {**evidence, **self.machine.context()}
        self.machine.trace('keypad', 'ui_key_consumed', count=self.consumed_presses, **self.last)
        self.machine.mark(self.MILESTONE, **self.last)

    def snapshot(self):
        return dict(supported_image=self.supported_image, active=self.hook is not None,
                    consumed_presses=self.consumed_presses, by_key=dict(self.by_key),
                    unmatched=dict(self.unmatched), last=dict(self.last) if self.last else None,
                    limitation='select/down native UI consumption only; no menu or rendering claim')

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
