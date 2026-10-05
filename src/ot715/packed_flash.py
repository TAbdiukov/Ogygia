"""Exact OT-715 packed-byte extraction sites in the copied NOR helper.

Only the consumed low byte is established. Upper halfword bits are discarded
by the original following shifts and remain unknown on odd ARM7 LDRH. This
compatibility observer supplies that byte, preserves flags, and leaves the
native masking, assembly, command stores and flash status polling intact.
"""
from hashlib import sha256
from types import MappingProxyType

from phoneemu.errors import Trap

SUPPORTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
CODE_START, CODE_END, RAW_DELTA = 0x00041C02, 0x00041CC8, 0x005BA5E8
RAM_START, RAM_END = 0x03000000, 0x03200000
# The original programmer also consumes caller-owned internal stack buffers
# (observed source220C/SP2198). This bank is mapped independently of the boot
# vector alias; the unsupported low vector page is deliberately excluded.
RAM_SOURCE_RANGES = ((0x00001000, 0x00060000), (RAM_START, RAM_END))
# PC: destination register, address register, immediate offset, source offset.
BYTE_LOAD_SITES = MappingProxyType({
    0x00041C56: (0, 0, 0, 0),
    0x00041C60: (1, 1, 0x1E, -1),
    0x00041C98: (0, 0, 0, 1),
    0x00041C9E: (1, 1, 0, 0),
})


class PackedFlashByteLoads:
    def __init__(self, machine):
        self.machine = machine
        raw = machine.firmware.data
        if (len(raw) != 0x600000 or machine.firmware.sha256 != SUPPORTED_SHA256 or
                sha256(raw).hexdigest() != SUPPORTED_SHA256):
            raise Trap('OT715 packed flash bytes require the exact supported firmware image')
        self.original_address = 0x03A00000 + CODE_START + RAW_DELTA
        self.code = raw[CODE_START + RAW_DELTA:CODE_END + RAW_DELTA]
        self.loads = 0
        self.hooks = [machine._code_hook(self.extract, pc) for pc in BYTE_LOAD_SITES]

    def extract(self, uc, address, size, data):
        cpu = self.machine.cpu
        destination, base, immediate, source_offset = BYTE_LOAD_SITES[address]
        operand = (cpu.reg(base) + immediate) & 0xFFFFFFFF
        if not operand & 1:
            return  # Aligned LDRH keeps its normal backend execution.
        if cpu.reg(15) != address or not cpu.cpsr & 0x20 or size != 2:
            raise Trap('OT715 packed flash byte extraction requires its exact Thumb site')
        for location in (CODE_START, self.original_address):
            if self.machine.read(location, len(self.code)) != self.code:
                raise Trap(f'OT715 packed flash byte native code changed at {location:#010x}')
        if cpu.reg(6) != 1:
            raise Trap('OT715 packed flash byte extraction requires native RAM-source mode one')
        source = self.machine.u32(cpu.reg(13) + 0x24)
        if operand != source + source_offset:
            raise Trap('OT715 packed flash byte operand differs from the native stack source')
        if not any(start <= operand < operand + 2 <= end
                   for start, end in RAM_SOURCE_RANGES):
            raise Trap(f'OT715 packed flash byte operand is outside established RAM: {operand:#010x}')
        if not any(region.base <= operand and operand + 2 <= region.base + region.size
                   and 'r' in region.permissions and 'w' in region.permissions
                   for region in self.machine.memory.descriptors):
            raise Trap('OT715 packed flash byte operand is not ordinary writable RAM')
        # Use the CPU reader so opaque-resource guards still inspect this
        # meaningful byte. No discarded adjacent byte is manufactured/read.
        raw = bytes(cpu.memory_read(operand, 1))
        if len(raw) != 1:
            raise Trap('OT715 packed flash byte reader returned an invalid width')
        value = raw[0]
        cpu.set_reg(destination, value)
        cpu.branch((address + 2) | 1)
        self.loads += 1
        self.machine.trace('cpu', 'ot715_packed_flash_byte', site=address,
                           operand=operand, destination=destination, value=value,
                           confidence='TENTATIVE odd-LDRH low-byte compatibility; upper bits discarded',
                           **self.machine.context())

    def snapshot(self):
        return dict(enabled=True, loads=self.loads, sites=list(BYTE_LOAD_SITES),
                    policy='only consumed low byte; discarded upper bits unknown; native flash path retained')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
