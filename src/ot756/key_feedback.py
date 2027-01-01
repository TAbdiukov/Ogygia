"""Window-local acknowledgement of native contact messages, never saved."""
from unicorn import UC_HOOK_CODE

from .firmware import IMAGE_SHA256
from .input import KEY_LOGICAL_CODES


ROUTER = 0x03B4C0EC
PRESS, RELEASE = 0x1680, 0x1684
CODE_SIZE = 16


class NativeKeyFeedback:
    def __init__(self, machine):
        self.machine, self.hook = machine, None
        self.held, self.registered = set(), set()
        self.closed = False
        self.unavailable_reason = None
        from .machine import OT756Machine
        from phoneemu.firmware import FirmwareImage

        image = getattr(machine, 'firmware', None)
        if type(machine) is not OT756Machine or type(image) is not FirmwareImage:
            self.unavailable_reason = 'Original OT756 runtime unavailable'
            return
        if (image.sha256 != IMAGE_SHA256 or type(image.data) is not bytes
                or image.data is not image.file_data):
            self.unavailable_reason = 'Original OT756 image differs'
            return
        self.image, self.image_data = image, image.data
        self.original = image.data[ROUTER-0x03000000:ROUTER-0x03000000+CODE_SIZE]
        try:
            if len(self.original) != CODE_SIZE or machine.read(ROUTER, CODE_SIZE) != self.original:
                raise ValueError('Original native key router differs')
            self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._observe, begin=ROUTER, end=ROUTER)
        except Exception as error:
            self.unavailable_reason = str(error)

    def set_held(self, code, pressed):
        if pressed and not self.closed:
            self.held.add(code)
        else:
            self.held.discard(code)
            self.registered.discard(code)

    def clear(self):
        self.held.clear()
        self.registered.clear()

    def _observe(self, uc, address, width, _data):
        if self.closed or self.unavailable_reason is not None:
            return
        m = self.machine
        try:
            if (address != ROUTER or width != 2 or m.cpu.reg(15) != ROUTER
                    or m.cpu.cpsr & 0x3F != 0x33):
                return
            if (m.firmware is not self.image or self.image.data is not self.image_data
                    or self.image.file_data is not self.image_data
                    or m.read(ROUTER, CODE_SIZE) != self.original):
                raise ValueError('Native key router identity changed')
            code, event = m.cpu.reg(0), m.cpu.reg(1)
            if code not in KEY_LOGICAL_CODES.values():
                return
            if event == PRESS and code in self.held:
                self.registered.add(code)
            elif event == RELEASE:
                self.registered.discard(code)
        except Exception as error:
            # Optional presentation must not interrupt original key delivery.
            self.unavailable_reason = str(error)
            self.clear()

    def close(self):
        self.closed = True
        self.clear()
        if self.hook is not None:
            try:
                self.machine.uc.hook_del(self.hook)
            except Exception:
                pass
            self.hook = None
