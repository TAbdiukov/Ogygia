"""One observed offline sleep callback with unavailable radio configuration.

PROVISIONAL HLE: omit only two native DSP enqueues whose resource2117/2009
pointers are still null. Original callback bookkeeping, dirty flags, stack
operations and timer/clock work execute. No packet, RX data or success result
is invented. Initialized configuration always retains its native path.
"""
from hashlib import sha256

from phoneemu.errors import Trap

from .factory_resources import EXPECTED_SHA256


CONFIG_POINTER, TEMPLATE_POINTER = 0x03098630, 0x030959D8
QUEUE, QUEUE_SIZE = 0x0309813C, 0x68
CONFIG_PC, TEMPLATE_PC = 0x13802, 0x16116


class OfflineDspSleep:
    RANGES = (
        (0x137EE, 0x1381C), (0x138D8, 0x1390C),
        (0x1610E, 0x1615A), (0x16420, 0x1644C),
        (0x03CC02E2, 0x03CC0388), (0x03CC03FC, 0x03CC04D4),
        (0x03CCA2D8, 0x03CCA2E0),
        (0x03CDB58C, 0x03CDB59C), (0x03CDB7AC, 0x03CDB7BC),
        (0x03CB436C, 0x03CB4378),
    )

    def __init__(self, machine):
        self.machine = machine
        if (machine.factory_fallback is None or machine.dsp_mailbox is None
                or not machine.dsp_mailbox.offline
                or machine.firmware.sha256 != EXPECTED_SHA256
                or sha256(machine.firmware.data).hexdigest() != EXPECTED_SHA256):
            raise Trap('OT715 offline DSP sleep requires its exact-image compatibility profile')
        raw = machine.firmware.data
        self.code = []
        for start, end in self.RANGES:
            offset = start + 0x507188 if start < 0x03000000 else start - 0x03A00000
            self.code.append((start, raw[offset:offset + end - start]))
        self.config_omissions = self.template_omissions = 0
        self.stack = self.queue_before = self.frame_before = None
        self.hooks = [machine._code_hook(observer, pc) for observer, pc in (
            (self.config, CONFIG_PC), (self.template, TEMPLATE_PC))]

    def _context(self, address):
        machine, cpu = self.machine, self.machine.cpu
        for pc, expected in self.code:
            if machine.read(pc, len(expected)) != expected:
                raise Trap(f'OT715 offline DSP sleep original code changed at {pc:#010x}')
        if (cpu.reg(15) != address or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or machine.dsp_mailbox.activation_completions != 1
                or machine.dsp_mailbox.active is not None
                or machine.u32(CONFIG_POINTER) or machine.u32(TEMPLATE_POINTER)
                or machine.read(0x030986B4, 4) != bytes(4)
                or machine.read(0x03094F9C, 1) != b'\0'
                or machine.read(0x03094804, 1) != b'\0'
                or machine.read(0x03093965, 1) != b'\2'
                or machine.u32(0x03093968) != 0x03CC02E3
                or machine.read(0x03093E00, 1) != b'\1'
                or machine.read(0x03098624, 1) != b'\1'
                or (cpu.reg(0), cpu.reg(1)) != (1, 0x03098620)
                or tuple(cpu.reg(reg) for reg in (4, 5, 6, 7)) !=
                   (0x03094850, 0x03093E7C, 0x03093E78, 0x03094804)):
            raise Trap('OT715 offline DSP sleep requires its exact native uninitialized radio context')

    def config(self, uc, address, size, data):
        # A populated resource2117 pointer must execute the original producer.
        if self.machine.u32(CONFIG_POINTER):
            return
        self._context(address)
        machine, cpu = self.machine, self.machine.cpu
        stack = cpu.reg(13)
        frame = machine.read(stack + 8, 24)
        if (self.config_omissions or self.template_omissions
                or cpu.reg(14) != 0x03CC0347
                or machine.u32(stack) != 0x03094804
                or machine.u32(stack + 4) != 0x03CC0347
                or machine.u32(stack + 28) != 0x03CB4375
                or machine.read(QUEUE, 2) != bytes(2)
                or machine.read(QUEUE + 0x64, 1) != b'\1'
                or machine.read(0x0309792A, 4) != b'\x31\x02\0\0'):
            raise Trap('OT715 offline DSP sleep requires its first exact native callback and empty queue')
        self.stack, self.frame_before = stack, frame
        self.queue_before = machine.read(QUEUE, QUEUE_SIZE)
        self.config_omissions += 1
        self._omit(address, 0x1381A, 'resource2117 configuration command')

    def template(self, uc, address, size, data):
        # A populated resource2009 pointer must execute the original enqueuer.
        if self.machine.u32(TEMPLATE_POINTER):
            return
        self._context(address)
        machine, cpu = self.machine, self.machine.cpu
        stack = cpu.reg(13)
        if (self.config_omissions != 1 or self.template_omissions
                or stack != self.stack - 8 or cpu.reg(14) != 0x03CCA2DF
                or machine.u32(stack) != 0x03094850
                or machine.u32(stack + 4) != 0x03CCA2DF
                or machine.u32(stack + 8) != 0x03094804
                or machine.u32(stack + 12) != 0x03CC0387
                or machine.read(stack + 16, 24) != self.frame_before
                or machine.read(QUEUE, QUEUE_SIZE) != self.queue_before):
            raise Trap('OT715 offline DSP sleep requires its paired native callback and unchanged queue')
        self.template_omissions += 1
        self._omit(address, 0x16158, 'resource2009 radio template')

    def _omit(self, address, epilogue, operation):
        self.machine.trace('hle', 'offline_dsp_sleep_omission', operation=operation,
                           confidence='PROVISIONAL offline modem policy',
                           source_pc=address, epilogue=epilogue, **self.machine.context())
        # Original PUSH/dirty flag have executed; original POP now returns.
        # Leave all registers, flags, queue data and command templates intact.
        self.machine.cpu.branch(epilogue | 1)

    def snapshot(self):
        return dict(enabled=True, confidence='PROVISIONAL offline modem policy',
                    config_omissions=self.config_omissions,
                    template_omissions=self.template_omissions,
                    paired=self.config_omissions == self.template_omissions == 1)

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
