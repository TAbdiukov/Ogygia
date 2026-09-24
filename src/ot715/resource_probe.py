"""Narrow compatibility for two original, already-zero NOR resource clears.

The native routine tries memset, compares the result, and only then selects its
NOR programming path. Preserve the array during the verified unarmed attempt;
the original load, comparison, branch and return instructions still execute.
"""
from hashlib import sha256

from phoneemu.errors import Trap


SUPPORTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
FIELDS = {0x5102: (0x03AF006E, 8, 0x03CF2B6B),
          0x5103: (0x03AF0076, 10, 0x03CF2B79)}
# Exact stores reached by these lengths/alignment in the unchanged memset.
STORES = {
    0x5102: {0x2E15C: ((0x03AF006E,), 1), 0x2E160: ((0x03AF006F,), 1),
             0x2E124: ((0x03AF0070,), 4), 0x2E140: ((0x03AF0074,), 1),
             0x2E144: ((0x03AF0075,), 1)},
    0x5103: {0x2E15C: ((0x03AF0076,), 1), 0x2E160: ((0x03AF0077,), 1),
             0x2E128: ((0x03AF0078, 0x03AF007C), 4)},
}
CODE_RANGES = ((0x03C215BC, 0x03C217D2, -IMAGE_BASE),
               (0x03C3D2E4, 0x03C3D2F4, -IMAGE_BASE),
               (0x03CF2B5C, 0x03CF2B7A, -IMAGE_BASE),
               (0x03CF2C24, 0x03CF2C28, -IMAGE_BASE),
               (0x0002E0A4, 0x0002E174, 0x00507188))


class ResourceWriteProbe:
    def __init__(self, machine):
        self.machine = machine
        raw = machine.firmware.data
        if (len(raw) != 0x600000 or machine.firmware.sha256 != SUPPORTED_SHA256
                or sha256(raw).hexdigest() != SUPPORTED_SHA256):
            raise Trap('OT715 resource write probe requires the exact supported firmware image')
        self.code = [(start, raw[start + delta:end + delta])
                     for start, end, delta in CODE_RANGES]
        self.header = raw[0xF0054:0xF0068]
        self.ignored_writes = self.ignored_bytes = 0
        self.field_bytes = {field: 0 for field in FIELDS}

    def ignore_write(self, physical, width, value):
        if not 0x03AF006E <= physical < 0x03AF0080:
            return False
        cpu, machine = self.machine.cpu, self.machine
        field, pc, sp = cpu.reg(6), cpu.reg(15), cpu.reg(13)
        if field not in FIELDS:
            raise Trap('OT715 resource write probe has an unverified resource ID')
        pointer, length, caller = FIELDS[field]
        addresses, expected_width = STORES[field].get(pc, ((), 0))
        if physical not in addresses or width != expected_width or value != 0:
            raise Trap('OT715 resource write probe has an unverified store/address/width/value')
        if (cpu.cpsr & 0x3F != 0x13 or cpu.reg(1) != 0 or cpu.reg(4) != 0
                or cpu.reg(7) != 0x10003C00 or not 0 <= cpu.reg(5) < 50
                or sp & 3 or not 0x03000000 <= sp < sp + 0x30 <= 0x03200000):
            raise Trap('OT715 resource write probe differs from its native ARM/SVC context')
        # The original memset pushes r3=0 and its Thumb return LR. Its caller's
        # resource-clear frame remains below this eight-byte frame throughout.
        if (machine.u32(sp) != 0 or machine.u32(sp + 4) != 0x03C216DB
                or machine.u32(sp + 0x14) != length
                or machine.u32(sp + 0x18) != pointer
                or machine.u32(sp + 0x2C) != caller):
            raise Trap('OT715 resource write probe differs from its native call frame')
        cache = 0x0308432C + cpu.reg(5) * 16
        if (machine.read(0x0308431C, 1) != b'\1'
                or machine.u32(cache) != 0x51
                or machine.u32(cache + 4) != 0x03AF0058
                or machine.u32(cache + 8) != 0x03AF005E
                or machine.read(cache + 0xD, 1) != b'\0'
                or machine.read(0x03AF0054, len(self.header)) != self.header):
            raise Trap('OT715 resource write probe has a changed native descriptor')
        for address, expected in self.code:
            if machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 resource write probe original code changed at {address:#010x}')
        flash = machine.flash
        if flash.state != 'ARRAY' or flash.pending is not None:
            raise Trap('OT715 resource write probe requires unarmed NOR array state')
        offset = pointer - flash.base
        if (bytes(flash.data[offset:offset + length]) != bytes(length)
                or machine.read(pointer, length) != bytes(length)):
            raise Trap('OT715 resource write probe only covers the original already-zero fields')
        self.ignored_writes += 1
        self.ignored_bytes += width
        self.field_bytes[field] += width
        machine.trace('flash', 'resource_zero_probe', resource=field, address=physical,
                      width=width, ignored_bytes=self.ignored_bytes,
                      confidence='STRONG INFERENCE native RAM/NOR probe; bounded compatibility',
                      **machine.context())
        return True

    def snapshot(self):
        return dict(enabled=True, ignored_writes=self.ignored_writes,
                    ignored_bytes=self.ignored_bytes, field_bytes=self.field_bytes.copy(),
                    policy='preserve original zero fields 5102/5103 during verified native clear probe',
                    limitation='does not authorize changed fields, NOR programming, or partition expansion')
