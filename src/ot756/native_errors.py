"""Window-local observation of original firmware error-log requests.

The native logger and its error handling still execute. Ordinary log messages
are not errors; bit15 of the logger's signed halfword argument selects its
error-handling branch. That flag alone does not prove a fatal condition.
No guest value or stop result is manufactured here.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from unicorn import UC_HOOK_CODE

from .firmware import IMAGE_SHA256

ENTRY, CODE_SIZE = 0x03B5CC04, 0x40


class NativeErrorObserver:
    def __init__(self, machine):
        self.machine, self.hook = machine, None
        self.pending = deque(maxlen=16)
        self.count = 0
        self.latest = None
        self.unavailable_reason = None
        from .machine import OT756Machine
        from phoneemu.firmware import FirmwareImage
        image = getattr(machine, 'firmware', None)
        if type(machine) is not OT756Machine or type(image) is not FirmwareImage:
            self.unavailable_reason = 'Original OT756 runtime unavailable'
            return
        if (type(image.file_data) is not bytes or type(image.data) is not bytes
                or sha256(image.file_data).hexdigest() != IMAGE_SHA256
                or image.data != image.file_data):
            self.unavailable_reason = 'Original OT756 image differs'
            return
        self.image = image
        self.image_data, self.image_raw = image.data, image.file_data
        self.original = image.data[ENTRY-0x03000000:ENTRY-0x03000000+CODE_SIZE]
        if len(self.original) != CODE_SIZE or machine.read(ENTRY, CODE_SIZE) != self.original:
            self.unavailable_reason = 'Original native error logger differs'
            return
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._observe, begin=ENTRY, end=ENTRY)

    def _observe(self, uc, address, width, data):
        m = self.machine
        if (address != ENTRY or width != 2 or m.firmware is not self.image
                or self.image.data is not self.image_data or self.image.file_data is not self.image_raw
                or m.read(ENTRY, CODE_SIZE) != self.original):
            self.unavailable_reason = 'Native error logger identity changed'
            return
        context = m.context()
        if context['pc'] != ENTRY or context['state'] != 'Thumb' or context['mode'] != 0x13:
            return
        error = m.cpu.reg(1) & 0xFFFF
        if not error & 0x8000:
            return
        self.count += 1
        row = dict(event=m.cpu.reg(0), error=error, code=error & 0x7FFF,
                   context=context, instruction_entries=m.instruction_entries)
        self.latest = row
        self.pending.append(row)

    def take(self):
        if not self.pending:
            return None
        row = self.pending[-1]
        self.pending.clear()
        return deepcopy(row)

    def snapshot(self):
        return dict(available=self.unavailable_reason is None, attached=self.hook is not None,
                    observed=self.count, latest=deepcopy(self.latest),
                    unavailable_reason=self.unavailable_reason)

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
