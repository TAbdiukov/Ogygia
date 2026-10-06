"""Host filter for two unchanged original power-arbitration shadow stores.

06003000's physical meaning remains UNKNOWN. This adapter only removes a
redundant host callback when the established retained value already matches;
it does not add sleep, clock changes, device completion or firmware shortcuts.
"""
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R6
from phoneemu.native_hooks import RepeatedCounterMMIO


class RepeatedWrites:
    BASE = 0x06000000
    # Raw external image STRH instructions, not decompiler-derived stores.
    RULES = {0x03C0B1C4: (0x060028DC, 3, b'\xa6\x83', UC_ARM_REG_R4, 28,
                         UC_ARM_REG_R6, True),
             0x03C0B22A: (0x06003000, 1, b'\x08\x80', UC_ARM_REG_R1, 0,
                         UC_ARM_REG_R0, False)}

    def __init__(self, machine, cache):
        self.machine, self.cache = machine, cache
        self.supported = (isinstance(cache, RepeatedCounterMMIO)
                          and machine.irq_gate_reads is not None
                          and machine.irq_gate_reads.supported)
        self.fast_writes = 0
        self.rebind()

    @property
    def enabled(self):
        return self.supported and self._bindings_valid and self.machine.irq_gate_reads.enabled

    def _retained(self, address):
        if address == 0x060028DC:
            return self.machine.irq.shadow.get(address)
        shadow = self.machine.devices.shadow
        if address not in shadow or address + 1 not in shadow:
            return None
        return shadow[address] | shadow[address + 1] << 8

    def rebind(self):
        self._bindings_valid = (self.machine.devices._device(0x060028DC, 2) is self.machine.irq
                                and self.machine.devices._device(0x06003000, 2) is None)
        if not self.supported:
            return
        self.cache.clear_repeated_writes()
        self.cache.repeated_enabled = self.enabled

    def before_slice(self):
        if not self.supported:
            return
        self.cache.repeated_enabled = self.enabled
        if not self.enabled:
            self.cache.clear_repeated_writes()
            return
        # Direct controller writes outside the mapped bus cannot retain stale
        # proofs across a CPU slice. Reset/state reconstruction also rebinds.
        for address, value, *_ in self.RULES.values():
            if self._retained(address) != value:
                self.cache.clear_repeated_writes(offset=address-self.BASE, width=2)

    def before_write(self, address, size):
        if not self.supported:
            return
        # Most other registers cannot overlap either retained shadow. Avoid
        # walking learned contexts for unrelated IRQ/configuration traffic.
        if ((address < 0x060028DE and 0x060028DC < address + size)
                or (address < 0x06003002 and 0x06003000 < address + size)):
            self.cache.clear_repeated_writes(offset=address-self.BASE, width=size)

    def observe(self, address, size, value):
        if not self.enabled or size != 2 or (address, value) not in (
                (0x060028DC, 3), (0x06003000, 1)):
            return
        cpu = self.machine.cpu
        pc, cpsr = cpu.execution_position()
        rule = self.RULES.get(pc)
        if rule is None or cpsr & 0x3F != 0x33:
            return
        target, expected, code, base_register, addend, source_register, known = rule
        if (address != target or value != expected or self._retained(address) != value
                or self.machine.read(pc, 2) != code
                or self.machine.firmware.data[pc-0x03A00000:pc-0x03A00000+2] != code):
            return
        # learn_repeated_write independently decodes this STRH's operands.
        self.cache.learn_repeated_write(offset=address-self.BASE, pc=pc, cpsr=cpsr,
            code=code, address_register=base_register, address_addend=addend,
            source_register=source_register, value=value)

    def record(self, offset, pc, cpsr, value):
        rule = self.RULES.get(pc)
        if (rule is None or cpsr & 0x3F != 0x33 or offset + self.BASE != rule[0]
                or value != rule[1]):
            raise RuntimeError('OT715 repeated store lacks its original shadow-write proof')
        self.fast_writes += 1
        return rule[-1]

    def close(self):
        if self.supported:
            self.cache.repeated_enabled = False
            self.cache.clear_repeated_writes()
