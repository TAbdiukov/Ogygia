"""Transport the passive GUI RAM-write count while the LCD owns the screen.

Guest RAM stores still execute. In this state the ordinary GUI observer only
increments its diagnostic count; first-pixel milestones and GUI dirty events
retain their original Python path. Live descriptor bytes guard every store.
"""
import ctypes

from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace
from phoneemu.memory_write_counter import create
from phoneemu.display import ScreenDescriptor
from . import display as display_policy
from .display import (OT715Display, GUI_DESCRIPTOR, GUI_HANDLE, GUI_OWNER,
                      GUI_NATIVE_BYTES)


_METHODS = {name: getattr(OT715Display, name) for name in
            ('_gui_guest_write', '_gui_pointer', '_read_gui_pointer',
             '_gui_code_matches', 'invalidate_gui_pointer', '_invalidate_gui_capture')}


class GUIWrites:
    def __init__(self, machine):
        self.machine, self.display = machine, machine.display
        self.enabled = True
        self.running = self._continue = False
        self._start = 0
        self._proof_identity = self._proofs = self._owners = None

    @property
    def counter(self):
        return self.display._gui_write_counter

    def install(self, address):
        self._proof_identity = None
        self._continue = False
        return create(self.machine.cpu.native_hooks, self.machine.uc,
            self.display._gui_guest_write, begin=address, size=GUI_NATIVE_BYTES,
            value=self.display.gui_writes, callback_kind=self.callback_kind)

    def _trusted(self):
        machine, display, counter = self.machine, self.display, self.counter
        return (self.enabled and type(display) is OT715Display and display._core is machine
            and display_policy.GUI_DESCRIPTOR == GUI_DESCRIPTOR
            and display_policy.GUI_HANDLE == GUI_HANDLE and display_policy.GUI_OWNER == GUI_OWNER
            and display_policy.GUI_NATIVE_BYTES == GUI_NATIVE_BYTES
            and machine.display is display and display.source == 'lcd_gram'
            and display._gui_supported and counter is not None
            and display._gui_hook == counter.hook and counter.hook is not None
            and type(display.gui_surface) is ScreenDescriptor
            and type(machine.milestones) is dict
            and 'MILESTONE_FIRST_FRAMEBUFFER_WRITE' in machine.milestones
            and machine.pending is None
            and getattr(machine.mark, '__func__', None) is CoreMachine.mark
            and getattr(machine.read, '__func__', None) is CoreMachine.read
            and getattr(machine.memory.read, '__func__', None) is AddressSpace.read
            and all(getattr(getattr(display, name), '__func__', None) is method
                    for name, method in _METHODS.items()))

    def callback_kind(self):
        # This complete canonical path cannot alter board clocks or device
        # policy. Unknown/replaced callbacks keep the opaque observer barrier.
        return 'board' if self._trusted() else 'observer'

    def _publish(self):
        counter = self.counter
        if counter is None:
            return
        counter.revoke()
        if not self.running or not self._trusted():
            return
        display = self.display
        if display._gui_pointer() != display.gui_surface.framebuffer:
            return
        expected = display._gui_pointer_owner
        if (type(expected) is not tuple or len(expected) != 3
                or any(type(raw) is not bytes or len(raw) != size
                       for raw, size in zip(expected, (0x54, 2, 2)))):
            return
        sources, owners, signature = [], [], []
        for address, raw in zip((GUI_DESCRIPTOR, GUI_HANDLE, GUI_OWNER), expected):
            for region, owner, pointer, offset, source in self.machine.memory._shared.values():
                if region.base <= address and address+len(raw) <= region.base+region.size:
                    actual = pointer+address-region.base
                    sources.append((actual, raw))
                    owners.append(owner)
                    signature.append((id(owner), actual, raw))
                    break
            else:
                return
        signature = tuple(signature)
        if signature != self._proof_identity:
            self._proofs = tuple(((ctypes.c_ubyte*len(raw)).from_address(address), raw)
                                 for address, raw in sources)
            self._owners = tuple(owners)
            counter.prepare(self._proofs, owners=self._owners)
            self._proof_identity = signature
        else:
            counter.resume()

    def before_cpu(self):
        self.running = bool(self.enabled and self.machine.lcd_writes.enabled)
        counter = self.counter
        self._start = counter.value if counter is not None else self.display.gui_writes
        # Most intervals contain no GUI stores. A successful ordinary observer
        # publishes the first proof; only ongoing drawing pays interval setup.
        if self._continue:
            self._publish()

    def after_write(self):
        self._publish()

    def before_callback(self):
        if self.counter is not None:
            self.display.__dict__['gui_writes'] = self.counter.value
            self.counter.revoke()

    def finish_cpu(self):
        counter = self.counter
        self._continue = bool(counter is not None and counter.value != self._start)
        self.before_callback()
        self.running = False

    def close(self):
        self.finish_cpu()
        self.display._drop_gui_hook()
        self._proof_identity = self._proofs = self._owners = None
