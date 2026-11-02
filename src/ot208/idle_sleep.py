"""Verified native IDLE sleep requests and interrupt-driven host sleep state.

This controller never advances time, stops an emulation engine, injects an IRQ,
acknowledges a source or fabricates SLEEP_CON readback. The machine owns those
execution boundaries and advances its existing device clocks while CPU is idle.
"""
import hashlib
from collections.abc import Mapping

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_idle_emi_fence import HELPER, HELPER_SOURCE, HELPER_SIZE, SAVED_RETURN


ADDRESS = 0x80000114
CALLER, CALLER_SIZE = 0x08101AD4, 0x30
CURRENT_TCB = 0x40006594
WRITE_SITES = {0x40000F10: (3, 0x40000F12), 0x40000F16: (1, 0x40000F18)}
MASK32 = 0xFFFFFFFF


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native MCU idle sleep: ' + detail)


class MCUIdleSleep:
    def __init__(self, firmware_data, *, memory_read, registers, clock, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Native MCU idle sleep enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Native MCU idle sleep requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Native MCU idle sleep unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, registers, clock)):
            raise ValueError('Native MCU idle sleep requires ordinary memory, registers and device clock callbacks')
        self.enabled, self._read, self._regs, self._clock = enabled, memory_read, registers, clock
        self._pending = self._entry = self._last_time = None
        self.sleeping = False
        self.requests = self.wakes = self.wake_checks = self.elapsed_sleep_ticks = 0
        self.first_request = self.last_request = self.last_wake = self.last_irq_observation = None

    @property
    def sequence_pending(self):
        return self._pending is not None

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        value = self._read(address, size)
        _guard(isinstance(value, (bytes, bytearray, memoryview)) and len(value) == size,
               'ordinary-memory capture is incomplete')
        return bytes(value)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _native_code(self):
        expected = self._image[HELPER_SOURCE - 0x08000000:HELPER_SOURCE - 0x08000000 + HELPER_SIZE]
        _guard(self._ordinary(HELPER_SOURCE, HELPER_SIZE) == expected
               and self._ordinary(HELPER, HELPER_SIZE) == expected,
               'external or copied native IDLE code/literals changed')
        offset = CALLER - 0x08000000
        _guard(self._ordinary(CALLER, CALLER_SIZE) == self._image[offset:offset + CALLER_SIZE],
               'native KAL task caller or required literals changed')

    def _idle_frame(self, sp):
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x28 <= 0x4000A000,
               'native IDLE frame is outside bounded SRAM')
        _guard(self._word(sp + 0x24) == SAVED_RETURN,
               'native IDLE saved KAL callback return changed')
        pointer = self._word(CURRENT_TCB)
        _guard(not pointer & 3 and any(start <= pointer < pointer + 0x68 <= end
               for start, end in ((0, 0x100000), (0x40000000, 0x4000A000))),
               'current native task pointer is not bounded writable memory')
        data = self._ordinary(pointer, 0x68)
        word = lambda offset: int.from_bytes(data[offset:offset + 4], 'little')
        base, size = word(0x24), word(0x30)
        _guard(word(0xC) == 0x5441534B and data[0x10:0x18].split(b'\0', 1)[0] == b'IDLE'
               and data[0x1A] == 255 and word(0x5C) == (HELPER | 1)
               and size >= 0x28 and 0x40000000 <= base <= sp and sp + 0x28 <= base + size <= 0x4000A000,
               'current native TASK is not the verified IDLE entry and stack')
        return pointer

    def _now(self, supplied=None):
        current = self._clock()
        _guard(type(current) is int and current >= 0
               and (supplied is None or type(supplied) is int and supplied == current)
               and (self._last_time is None or current >= self._last_time),
               'device clock is invalid, inconsistent or moved backwards')
        self._last_time = current
        return current

    def read_override(self, address, width, **kwargs):
        return None  # Primary SLEEP_CON is write-only; the existing owner handles explicit shadow policy.

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != ADDRESS:
            return False
        if type(value) is int and value == 0:
            _guard(not self.sequence_pending and not self.sleeping,
                   'native zero clear cannot execute while a sleep store is pending or CPU is blocked')
            return False  # Existing exact native startup/IRQ-clear owner remains responsible.
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and type(pc) is int and pc in WRITE_SITES
               and value == WRITE_SITES[pc][0] and not self.sequence_pending and not self.sleeping,
               'only the exact native MCU1 or MCU+AHB3 sleep store is supported')
        self._native_code()
        pointer = self._idle_frame(sp)
        entry = tuple(self._regs(index) for index in range(15))
        _guard(all(type(item) is int and 0 <= item <= MASK32 for item in entry)
               and entry[4] <= 4999 and entry[6] == 1 and entry[7] == 0x4000612C
               and entry[13] == sp and type(self._regs(15)) is int and self._regs(15) == pc
               and ((value == 3 and entry[0] == 3 and entry[1] == 0x80000100
                     and self._word(0x40006130) == 2)
                    or (value == 1 and entry[0] == 0x80000100)),
               'native IDLE sleep store source registers/state changed')
        self._entry = entry
        self._pending = dict(value=value, store_pc=pc, poststore_pc=WRITE_SITES[pc][1],
                             frame_sp=sp, tcb_pointer=pointer, store_time=self._now())
        return True  # The parent commits its known request shadow and arms the post-store gate.

    set_request = write_override

    def commit_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None, **kwargs):
        if not self.sequence_pending:
            return False
        pending = self._pending
        _guard(type(pc) is int and pc == pending['poststore_pc'] and sp == pending['frame_sp']
               and type(self._regs(15)) is int and self._regs(15) == pc,
               'sleep request did not reach its exact first post-store native boundary')
        self._native_code()
        _guard(self._idle_frame(sp) == pending['tcb_pointer']
               and all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                       for index in range(15)),
               'native sleep task/frame/context changed during its store')
        _guard(all(value is None or type(value) is int and value == self._entry[index]
                   for index, value in enumerate((r0, r1, r2)))
               and type(cpsr) is int and 0 <= cpsr <= MASK32 and cpsr & 0xFF == 0xF3,
               'native sleep store register arguments or masked Thumb-SVC context changed')
        now = self._now()
        self.requests += 1
        self.last_request = dict(pending, sequence=self.requests, commit_time=now,
            committed_cpsr=cpsr, stop_mcu=True, stop_ahb=pending['value'] == 3)
        if self.first_request is None:
            self.first_request = dict(self.last_request)
        self._pending = None
        self.sleeping = True
        return True

    observe_instruction = commit_instruction

    def wake(self, irq_snapshot, time=None):
        if not self.enabled or not self.sleeping:
            return False
        _guard(isinstance(irq_snapshot, Mapping), 'wake requires actual controller metadata')
        values = {key: irq_snapshot.get(key) for key in ('mask', 'mode', 'pending', 'asserted', 'requests')}
        active, can_deliver = irq_snapshot.get('active'), irq_snapshot.get('can_deliver')
        _guard(all(type(value) is int and 0 <= value <= MASK32 for value in values.values())
               and (active is None or type(active) is int and 0 <= active < 32)
               and type(can_deliver) is bool
               and values['requests'] == (values['pending'] | (values['asserted'] & values['mode'])),
               'wake interrupt request/mask/level metadata is invalid')
        eligible = values['requests'] & ~values['mask'] & MASK32
        _guard(can_deliver == (active is None and bool(eligible)),
               'wake eligibility disagrees with the actual controller arbitration state')
        now = self._now(time)
        self.wake_checks += 1
        self.last_irq_observation = dict(values, active=active, can_deliver=can_deliver,
                                          eligible_mask=eligible, time=now)
        if not can_deliver:
            return False
        elapsed = now - self.last_request['commit_time']
        self.wakes += 1
        self.elapsed_sleep_ticks += elapsed
        self.last_wake = dict(sequence=self.wakes, request_sequence=self.requests, time=now,
            elapsed_device_ticks=elapsed, eligible_mask=eligible,
            hardware_lines=[line for line in range(32) if eligible & (1 << line)])
        self.sleeping = False
        return True  # No cause read, controller acknowledge or CPU exception is performed here.

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: verified native IDLE sleep with eligible-controller IRQ wake',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, sleeping=self.sleeping,
            sequence_pending=self.sequence_pending, requests=self.requests, wakes=self.wakes,
            wake_checks=self.wake_checks, elapsed_device_ticks=self.elapsed_sleep_ticks,
            pending_request=None if self._pending is None else dict(self._pending),
            first_request=None if self.first_request is None else dict(self.first_request),
            last_request=None if self.last_request is None else dict(self.last_request),
            last_wake=None if self.last_wake is None else {**self.last_wake,
                'hardware_lines': list(self.last_wake['hardware_lines'])},
            last_irq_observation=None if self.last_irq_observation is None else dict(self.last_irq_observation),
            cpu_mask='wake eligibility independent of CPU I/F flags; firmware restores CPSR normally',
            request_shadow='historical native write only; physical WO readback/autoclear UNKNOWN',
            time='machine advances existing device deadlines; controller never admits instructions or advances a clock',
            irq_acknowledgement_reset_dma_hreq_and_dsp_stop='not implemented by this controller')
