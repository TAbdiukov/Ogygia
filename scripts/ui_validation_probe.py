"""Read-only W5200 home-screen readiness for external-firmware UI validators.

These are the same native observations used by the Names regression. A nonblank
LCD or an installed idle key map can precede the end of WELCOME; neither alone
authorizes sending the first menu key. No guest memory or execution is changed.
"""
from unicorn import UC_HOOK_CODE


class NativeIdleProbe:
    def __init__(self, machine):
        self.machine = machine
        self.render = None
        address = machine.code_base + 0x1342C0
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._on_render,
                                       begin=address, end=address)

    def _on_render(self, uc, address, size, data=None):
        # Original sub_1330D8 requests the home rendering via sub_1342C0(1).
        # Retain prior evidence: identical later flushes advance the counter but
        # may retain the cached Frame.number of the first changed home frame.
        if self.machine.cpu.reg(0) == 1 and self.render is None:
            self.render = dict(tick=self.machine.virtual_ticks,
                               frame_before=self.machine.display.counts['main'])

    def ready(self):
        machine = self.machine
        frame = machine.display.frames.get('main')
        if (self.render is None or frame is None
                or frame.number <= self.render['frame_before']
                or not machine.sim.firmware_ready or not machine.network.registered
                or machine.u32(0x08131F20) != 0
                or machine.read(0x081320E4, 1) != b'\x01'):
            return None
        descriptor = machine.u32(0x08141A48 + 8 * 21)
        if (not descriptor or machine.read(descriptor, 2) != b'\x15\x00'
                or machine.read(descriptor + 2, 2) != b'\x8f\x21'):
            return None
        return dict(self.render, observed_tick=machine.virtual_ticks,
                    frame=frame.number, digest=frame.digest)

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
