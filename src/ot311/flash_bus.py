"""RAM-backed OT-311 NOR view, following the OT-715 flash-bus split.

Array reads execute from the mapped window. Guest stores still land in that
window because Unicorn cannot cancel them, so each store is applied to the
command model and the committed array bytes are restored before the next
instruction. Program and erase completion update the same backing bytes.
"""
from unicorn import UC_HOOK_MEM_WRITE

from phoneemu.errors import Trap


class DescriptorNorBus:
    def __init__(self, machine, nor):
        self.machine = machine
        self.nor = nor
        self.uc = machine.uc
        self._pending = []
        self._restore_gate = machine.cpu.native_hooks.pending_code_hook(
            self.uc, self._before_next_instruction)
        self._write_hook = self.uc.hook_add(
            UC_HOOK_MEM_WRITE, self._write,
            begin=nor.base, end=nor.base + nor.size - 1)
        machine.memory.write(nor.base, bytes(nor.data))

    def _write(self, uc, access, address, width, value, _user):
        # Queue the repair first. Unicorn still commits the store after this
        # callback, including when the command model traps.
        self._pending.append((address, width))
        self._restore_gate.arm()
        try:
            self.nor.write(address, width, value)
        except Trap as error:
            self.machine.pending = ('trap', str(error))
            uc.emu_stop()
            return
        except Exception as error:
            self.machine.pending = (
                'trap',
                f'OT311 NOR bus at PC={self.machine.cpu.reg(15):#010x}: '
                f'{type(error).__name__}: {error}')
            uc.emu_stop()
            return
        if self.nor.last_change is not None:
            self._pending.append(self.nor.last_change)

    def _before_next_instruction(self, uc, address, size, data):
        if self._pending:
            self.restore()

    def restore(self):
        """Put committed NOR bytes back after command stores."""
        self._restore_gate.disarm()
        pending, self._pending = self._pending, []
        for address, width in pending:
            if width <= 0:
                continue
            start = max(address, self.nor.base)
            end = min(address + width, self.nor.base + self.nor.size)
            if start >= end:
                continue
            offset = start - self.nor.base
            self.machine.memory.write(start, bytes(self.nor.data[offset:offset + end - start]))

    def snapshot(self):
        return dict(pending=len(self._pending), base=self.nor.base, size=self.nor.size)
