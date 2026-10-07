"""Executable NOR bus views without persisting command/status overlay bytes.

Unicorn's mapped RAM stores cannot be cancelled by a memory-write hook. Each
guest command is therefore followed by restoration from the committed NOR
array, before the next instruction and again at every machine run boundary.
Only real device completion changes the backing array and translated code.
"""
from dataclasses import dataclass

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from phoneemu.errors import Trap


@dataclass(frozen=True)
class FlashMapping:
    guest_base: int
    size: int
    physical_base: int


class FlashBus:
    def __init__(self, machine, flash, mappings):
        self.machine, self.flash = machine, flash
        self.uc, self.cpu = machine.uc, machine.cpu
        self.mappings = tuple(FlashMapping(*mapping) for mapping in mappings)
        for index, mapping in enumerate(self.mappings):
            if (any(type(value) is not int for value in (
                    mapping.guest_base, mapping.size, mapping.physical_base))
                    or mapping.guest_base < 0 or mapping.size <= 0
                    or mapping.guest_base + mapping.size > 1 << 32
                    or not flash.base <= mapping.physical_base
                    or mapping.physical_base + mapping.size > flash.base + flash.size):
                raise ValueError('Flash bus views must fit the guest address space and physical NOR')
            if any(mapping.guest_base < old.guest_base + old.size
                   and old.guest_base < mapping.guest_base + mapping.size
                   for old in self.mappings[:index]):
                raise ValueError('Flash bus guest views cannot overlap')
        self._pending = []
        # Device-local, immutable virtual board data. It changes the ARRAY
        # view only; the supplied image and writable NOR delta stay untouched.
        self._array_overlays = ()
        self._hooks = []
        self._callback_depth = 0
        self._read_gates = []
        self._previous_bus_change = flash.on_bus_change
        self._previous_change = flash.on_change
        self._previous_memory_read = self.cpu.memory_read
        self._sync(flash.base, bytes(flash.data))
        flash.on_change = self._changed
        flash.on_bus_change = self._refresh_read_gates
        # ARM7 unaligned-load correction uses an explicit host read after its
        # cancelled native transaction. It must still see the device's status.
        self.cpu.memory_read = self._corrected_read
        # Install before translation: a dynamic hook at PC + instruction size
        # misses loads that write PC and can miss an already translated block.
        # This OT-only observer repairs at the next actual instruction, whatever
        # its address. A native flag skips Python entry while no repair is
        # pending; the observer itself remains installed before translation.
        self._restore_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self._before_next_instruction)
        self._hooks.append(self._restore_gate.hook)
        for mapping in self.mappings:
            gate = self.cpu.native_hooks.filtered_read_hook(self.uc, self._read,
                begin=mapping.guest_base, end=mapping.guest_base + mapping.size - 1,
                user_data=mapping, widths=(1, 2, 4))
            self._read_gates.append(gate)
            self._hooks.append(gate.hook)
            self._hooks.append(self.uc.hook_add(UC_HOOK_MEM_WRITE, self._write,
                begin=mapping.guest_base, end=mapping.guest_base + mapping.size - 1,
                user_data=mapping))
        self._refresh_read_gates()

    def _refresh_read_gates(self):
        array = (self.flash.state == 'ARRAY' and self.flash.pending is None
                 and not self._pending)
        for gate in self._read_gates:
            (gate.arm if array else gate.disarm)()
        if self._previous_bus_change is not None:
            self._previous_bus_change()

    def _translate(self, mapping, address, width):
        if width <= 0 or not mapping.guest_base <= address < address + width <= mapping.guest_base + mapping.size:
            raise Trap(f'OT715 NOR access crosses mapped view: {address:#010x}, width={width}')
        return mapping.physical_base + address - mapping.guest_base

    def _sync(self, address, data, *, invalidate=True):
        """Synchronize committed bytes, including separate/shared alias views."""
        data = self._overlay_bytes(address, data)
        for mapping in self.mappings:
            start = max(address, mapping.physical_base)
            end = min(address + len(data), mapping.physical_base + mapping.size)
            if start < end:
                write = self.machine.memory.write_code if invalidate else self.machine.write
                write(mapping.guest_base + start - mapping.physical_base,
                      data[start - address:end - address])

    def _overlay_bytes(self, address, data):
        result = bytearray(data)
        for base, overlay in self._array_overlays:
            start, end = max(address, base), min(address+len(result), base+len(overlay))
            if start < end:
                result[start-address:end-address] = overlay[start-base:end-base]
        return bytes(result)

    def install_array_overlay(self, address, data):
        """Install protected ARRAY data without changing physical NOR bytes."""
        if (type(address) is not int or type(data) is not bytes or not data
                or not self.flash.base <= address < address+len(data) <= self.flash.base+self.flash.size
                or self.flash.pending is not None or self.flash.state != 'ARRAY'
                or any(address < end and start < address+len(data)
                       for start, end in self.flash.writable_ranges)
                or any(address < start+len(old) and start < address+len(data)
                       for start, old in self._array_overlays)):
            raise Trap('OT715 virtual ARRAY overlay requires a bounded, protected, idle NOR extent')
        self._array_overlays += ((address, data),)
        self._sync(address, data)

    def validate_array_overlays(self, expected):
        """Saved overlays must equal freshly derived device policy bytes."""
        if (type(self._array_overlays) is not tuple or type(expected) is not tuple
                or any(type(row) is not tuple or len(row) != 2
                       or type(row[0]) is not int or type(row[1]) is not bytes
                       for row in self._array_overlays)
                or self._array_overlays != expected):
            raise Trap('OT715 saved virtual ARRAY overlay differs from current board data')

    def _bus_value(self, address, width, value):
        # Identification and busy status remain physical device results. An
        # operation elsewhere still exposes the protected virtual ARRAY bytes.
        operation = self.flash.pending
        busy = operation is not None and address < operation.end and operation.address < address+width
        if self.flash.state not in ('AUTOSELECT', 'QUERY') and not busy:
            return int.from_bytes(self._overlay_bytes(address, value.to_bytes(width, 'little')), 'little')
        return value

    def _changed(self, address, data):
        if self._callback_depth:
            # Completion can occur while servicing the very read that reports
            # the final value. Invalidating code inside that memory callback
            # invalidates its native transaction too; defer cache maintenance.
            self._sync(address, data, invalidate=False)
            self._pending.append((address, len(data)))
            self._refresh_read_gates()
            self._restore_gate.arm()
        else:
            self._sync(address, data)
        if self._previous_change is not None:
            self._previous_change(address, data)

    def _queue_restore(self, mapping, address, width):
        start = max(address, mapping.guest_base)
        end = min(address + width, mapping.guest_base + mapping.size)
        if start < end:
            self._pending.append((mapping.physical_base + start - mapping.guest_base, end - start))
            self._refresh_read_gates()
            self._restore_gate.arm()

    def _fail(self, error):
        self.machine.pending = ('trap', f'OT715 NOR bus at PC={self.cpu.reg(15):#010x}: '
                                f'{type(error).__name__}: {error}')
        self.uc.emu_stop()

    def _write(self, uc, access, address, width, value, mapping):
        # Queue first: even a rejected/unsupported command is still written by
        # Unicorn after emu_stop(), and must never contaminate executable ROM.
        try:
            self._callback_depth += 1
            self._queue_restore(mapping, address, width)
            physical = self._translate(mapping, address, width)
            if any(physical < start+len(data) and start < physical+width
                   for start, data in self._array_overlays):
                raise Trap('OT715 virtual factory ARRAY data is read-only')
            # The verified resource-clear routine first attempts an ordinary
            # zero fill, then compares before deciding to issue NOR commands.
            # These scoped array-mode stores have no device effect; the normal
            # restore above still repairs Unicorn's mapped-memory write.
            probe = getattr(self.machine, 'resource_write_probe', None)
            ignored_probe = (probe is not None and self.flash.state == 'ARRAY'
                             and self.flash.pending is None
                             and probe.ignore_write(physical, width, value))
            if not ignored_probe:
                self.flash.write(physical, width, value)
        except Exception as error:
            self._fail(error)
        finally:
            self._callback_depth -= 1

    def _read(self, uc, access, address, width, value, mapping):
        if self.cpu.suppress_mmio_read:
            return
        try:
            self._callback_depth += 1
            physical = self._translate(mapping, address, width)
            if self.flash.state == 'ARRAY' and self.flash.pending is None and not self._pending:
                # The synchronized mapping already contains the committed NOR
                # array. Ordinary loads need access validation, not two copies
                # of the same bytes through read()/array_read(). Keep queued
                # overlays and every command/status phase on the full path.
                self.flash._extent(physical, width)
                return
            value = self.flash.read(physical, width)
            value = self._bus_value(physical, width, value)
            wait = getattr(self.machine, 'nor_poll_wait', None)
            if wait is not None:
                wait.observe(address, physical, width, value)
            committed = int.from_bytes(self._overlay_bytes(physical,
                self.flash.array_read(physical, width).to_bytes(width, 'little')), 'little')
            if value != committed:
                self._queue_restore(mapping, address, width)
                # This is a transient data-bus result. Instruction fetches use
                # committed bytes again at the next instruction boundary.
                self.machine.write(address, value.to_bytes(width, 'little'))
        except Exception as error:
            self._fail(error)
        finally:
            self._callback_depth -= 1

    def _corrected_read(self, address, width):
        mapping = next((mapping for mapping in self.mappings
                        if mapping.guest_base <= address < mapping.guest_base + mapping.size), None)
        if mapping is None:
            return self._previous_memory_read(address, width)
        physical = self._translate(mapping, address, width)
        value = self._bus_value(physical, width, self.flash.read(physical, width))
        return value.to_bytes(width, 'little')

    def _before_next_instruction(self, uc, address, size, data):
        if not self._pending:
            return
        try:
            self.restore()
        except Exception as error:
            self._fail(error)

    def restore(self):
        """Repair overlays after every CPU run, including stopped/error runs."""
        self._restore_gate.disarm()
        pending, self._pending = self._pending, []
        for address, width in pending:
            offset = address - self.flash.base
            self._sync(address, bytes(self.flash.data[offset:offset + width]))
        self._refresh_read_gates()

    def close(self):
        self.restore()
        self._restore_gate.close()
        read_hooks = {gate.hook for gate in self._read_gates}
        for gate in self._read_gates:
            gate.close()
        for hook in self._hooks[1:]:
            if hook not in read_hooks:
                self.uc.hook_del(hook)
        self._hooks.clear()
        self._read_gates.clear()
        self.flash.on_change = self._previous_change
        self.flash.on_bus_change = self._previous_bus_change
        self.cpu.memory_read = self._previous_memory_read
