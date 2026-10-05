"""Retire draining host PCM at the original Sounds-preview cancellation.

The native generic stream stop can be absent after its record becomes idle.
The Sounds page still calls 03D5B4AE -> 03DC8BEC to cancel its timers/source.
This observer only stops owned, naturally completed host output. It never
modifies a guest register, queue, return value, timer or sound lifecycle.
"""
from hashlib import sha256

from unicorn import UcError

from phoneemu.errors import Trap


class NativeSoundCancelObserver:
    PC = 0x03D5B4C2
    EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
    UI_ENTRY = 0x03DF07DD
    CALLERS = (0x03D5B881, 0x03D5BB63, 0x03D5BB7B, 0x03D5BC19)
    RANGES = ((0x03D5B4AE, 0x03D5B4D0),
              (0x03D5B866, 0x03D5B882), (0x03D5BB5C, 0x03D5BB80),
              (0x03D5BC0E, 0x03D5BC20), (0x03DC8BA4, 0x03DC8C26))

    def __init__(self, machine):
        self.machine = machine
        image = machine.firmware.data
        self.supported_image = (len(image) == 0x600000
            and machine.firmware.sha256 == self.EXPECTED_SHA256
            and sha256(image).hexdigest() == self.EXPECTED_SHA256)
        self.code = [(start, image[start-0x03A00000:end-0x03A00000])
                     for start, end in self.RANGES] if self.supported_image else []
        self.observed = self.retired = 0
        self.hook = machine._code_hook(self.observe, self.PC) if self.supported_image else None

    def _context(self, address):
        m, cpu = self.machine, self.machine.cpu
        if (address != self.PC or cpu.reg(15) != self.PC
                or cpu.cpsr & 0x3F != 0x33
                or m.factory_fallback is None or not m.factory_fallback.active):
            return None
        current = m.u32(0x25D4)
        task = next((task for task in m.tasks if task['tcb'] == current
                     and task['entry'] == self.UI_ENTRY and task['handle'] == 7), None)
        if task is None or current & 3 or not 0x1000 <= current <= 0x5FFE0:
            return None
        base, length, stack = task['stack_base'], task['stack_size'], cpu.reg(13)
        if (not 0x03000000 <= base < base+length <= 0x03200000
                or stack & 3 or not base+4 <= stack <= base+length-8
                or m.u32(current+0x18) != base or m.u32(current+0x1C) != length
                or m.u32(base) != self.UI_ENTRY
                or cpu.reg(14) not in self.CALLERS
                or m.u32(stack+4) != cpu.reg(14)):
            return None
        view = m.u32(0x030989AC)
        if view & 3 or not 0x03000000 <= view <= 0x03200000-0x94:
            return None
        source = m.u32(view+0x8C)
        flags = m.u32(view+0x90)
        if (cpu.reg(0) != int.from_bytes(m.read(view+0x88, 2), 'little')
                or cpu.reg(1) != int.from_bytes(m.read(view+0x8A, 2), 'little')
                or cpu.reg(2) != 7 or cpu.reg(3) != source
                or m.u32(stack) != flags or (flags >> 8) & 255 != 1 or not source):
            return None
        if any(m.read(start, len(expected)) != expected for start, expected in self.code):
            return None
        return source, current, stack, view

    def observe(self, uc, address, size, data):
        if not self.supported_image:
            return
        try:
            context = self._context(address)
        except (Trap, UcError):
            return  # An unsupported call retains the original firmware path.
        if context is None:
            return
        source, current, stack, view = context
        m = self.machine
        guard = getattr(getattr(m, 'dsp_mailbox', None), 'guard', None)
        owners = (('ot715-melody', getattr(guard, 'melody_stream', None)),
                  ('ot715-ial-tone', getattr(m, 'ial_tone', None)))
        matching = []
        for channel, owner in owners:
            descriptor = getattr(owner, 'descriptor', None)
            if (isinstance(descriptor, bytes) and len(descriptor) == 12
                    and int.from_bytes(descriptor[:4], 'little') == source
                    and owner.admits(descriptor)):
                matching.append(channel)
        if not matching:
            return
        self.observed += 1
        retired = []
        for channel in matching:
            # Only HostAudio.finish() marks a naturally completed channel.
            # Active cancellation still belongs to the original device STOP.
            if channel in m.host_audio.finishing:
                m.host_audio.stop(channel)
                self.retired += 1
                retired.append(channel)
        m.trace('audio', 'ot715_native_preview_cancel', source=source, task=current,
                stack=stack, view=view, retired=retired,
                evidence='original Sounds timer/source cancellation; host output only',
                **m.context())

    def snapshot(self):
        return dict(supported_image=self.supported_image, observed=self.observed,
                    retired=self.retired, policy='original Sounds cancellation retires draining host PCM only')

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
