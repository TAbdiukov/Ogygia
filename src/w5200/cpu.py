"""Replaceable ARMv4T CPU backend with explicit ARM7 compatibility checks.

Unicorn TI925T performs byte-spanning unaligned LDRs. ARM7 instead reads the
aligned word and rotates right by 8 * address[1:0]. This small compatibility
path corrects only decoded single-word LDR forms, never arbitrary transfers.
Reference: ARM ARM DDI0100I, LDR operation/alignment and addressing mode 2:
https://documentation-service.arm.com/static/5f8dacc8f86e16515cdb865a
Unaligned stores remain the backend/device bus's responsibility. A write-hook
stop cannot cancel Unicorn's store, and NOR command writes deliberately use odd
bus addresses; this read-compatibility layer never intercepts those commands.
Full Unicorn contexts retain banked architectural state.
"""
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_ERR_EXCEPTION, UC_ERR_READ_UNMAPPED, UC_ERR_READ_PROT, UC_HOOK_CODE
from unicorn.arm_const import *
from .trace import Trap
from .native_hooks import NativeHooks

REGS = [UC_ARM_REG_R0 + n for n in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC]
MASK32 = 0xFFFFFFFF


def ror32(value, amount):
    amount &= 31
    return ((value >> amount) | (value << ((32 - amount) & 31))) & MASK32


class UnicornCPU:
    def __init__(self, model="TI925T", *, arm7_unaligned=True, trace=None, memory_read=None,
                 halfword_policy="strict", halfword_sites=(), halfword_ram_ranges=(),
                 native_hooks="auto", thumb_bx_pc_policy="strict", thumb_bx_pc_sites=()):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.ctl_set_cpu_model({"TI925T": UC_CPU_ARM_TI925T, "ARM926": UC_CPU_ARM_926}[model])
        # Preserve backend privileged reset state; do not apply firmware's 0xD3.
        if self.cpsr & 0x1F == 0x10:
            self.uc.reg_write(UC_ARM_REG_CPSR, (self.cpsr & ~0x1F) | 0x13)
        if self.cpsr & 0x20:
            self.uc.reg_write(UC_ARM_REG_CPSR, self.cpsr & ~0x20)
        self.initial_cpsr = self.cpsr
        self.trace = trace or (lambda *args, **kwargs: None)
        self.memory_read = memory_read or self.uc.mem_read
        self.unaligned_loads = 0
        self.unaligned_halfword_loads = 0
        if halfword_policy not in {"strict", "bytewise-scoped"}:
            raise ValueError("halfword_policy must be strict or bytewise-scoped")
        self.halfword_policy = halfword_policy
        self.halfword_sites = frozenset(halfword_sites)
        if any(not isinstance(pc, int) or not 0 <= pc <= MASK32 or pc & 3 for pc in self.halfword_sites):
            raise ValueError("Halfword policy sites must be aligned ARM instruction addresses")
        self.halfword_ram_ranges = tuple(tuple(region) for region in halfword_ram_ranges)
        if any(len(region) != 2 or not all(isinstance(v, int) for v in region)
               or region[0] < 0 or region[1] <= 0 or sum(region) > 0x100000000
               for region in self.halfword_ram_ranges):
            raise ValueError("Halfword policy ranges must be valid guest RAM extents")
        if thumb_bx_pc_policy not in {"strict", "word-align-scoped"}:
            raise ValueError("thumb_bx_pc_policy must be strict or word-align-scoped")
        self.thumb_bx_pc_policy = thumb_bx_pc_policy
        self.thumb_bx_pc_sites = frozenset(thumb_bx_pc_sites)
        if any(type(pc) is not int or not 14 <= pc <= MASK32 - 50 or pc & 3 != 2
               for pc in self.thumb_bx_pc_sites):
            raise ValueError("Thumb BX PC sites must be halfword-aligned non-word-aligned addresses")
        self.thumb_bx_pc_branches = 0
        self._pending_thumb_bx_pc = None
        self.thumb_bx_pc_hooks = [self.uc.hook_add(UC_HOOK_CODE, self._thumb_bx_pc_hook,
            begin=pc, end=pc) for pc in sorted(self.thumb_bx_pc_sites)]
        self.last_compatibility_event = None
        self.last_stop_reason = None
        self._pending_unaligned = None
        self.native_hooks = NativeHooks(native_hooks)
        self.alignment_hook = None
        if arm7_unaligned:
            self.alignment_hook = self.native_hooks.alignment_hook(self.uc, self._memory_read_hook)

    @property
    def suppress_mmio_read(self):
        """Machine MMIO readers must discard aborted native read side effects.

        Unicorn may fetch two adjacent device words after the memory hook has
        stopped an unaligned instruction. The corrected aligned read runs only
        after this flag clears. Returning an ignored zero here is a backend
        cancellation mechanism, not a guest-visible MMIO default.
        """
        return self._pending_unaligned is not None

    @property
    def cpsr(self): return self.uc.reg_read(UC_ARM_REG_CPSR)
    def reg(self, n): return self.uc.reg_read(REGS[n])
    def set_reg(self, n, v): self.uc.reg_write(REGS[n], v & MASK32)
    def branch(self, address):
        self.uc.reg_write(UC_ARM_REG_CPSR, (self.cpsr & ~0x20) | ((address & 1) << 5))
        self.uc.reg_write(UC_ARM_REG_PC, address)
    def return_call(self, result=0):
        self.set_reg(0, result)
        self.branch(self.reg(14))
    def save(self): return self.uc.context_save()
    def restore(self, context): self.uc.context_restore(context)

    def _memory_read_hook(self, uc, access, address, size, value, user):
        if size <= 1 or not address % size:
            return
        if self._pending_unaligned is None:
            self._pending_unaligned = dict(pc=self.reg(15), address=address,
                                           width=size, cpsr=self.cpsr)
        # Runtime-probed Unicorn behavior: this stops BEFORE the load and its
        # writeback. Applying rotation after a raw load would already be too late.
        uc.emu_stop()

    def _alignment_trap(self, pending, reason):
        self.last_stop_reason = "unsupported_unaligned_access"
        self.last_compatibility_event = dict(pending, reason=reason)
        self.trace("cpu", "unaligned_trap", **self.last_compatibility_event)
        raise Trap(f"ARM7 unaligned access: {reason}; pc={pending['pc']:#010x}, "
                   f"address={pending['address']:#010x}, width={pending['width']}, "
                   f"opcode={pending.get('opcode', 0):#010x}, cpsr={pending['cpsr']:#010x}")

    @staticmethod
    def _condition_passed(condition, cpsr):
        n, z, c, v = [(cpsr >> bit) & 1 for bit in (31, 30, 29, 28)]
        values = [z, not z, c, not c, n, not n, v, not v,
                  c and not z, not c or z, n == v, n != v,
                  not z and n == v, z or n != v, True, False]
        return bool(values[condition])

    def _shifted_offset(self, opcode, pending, writeback, rn):
        if opcode & 0x10:
            self._alignment_trap(pending, "register-specified shift is not a valid ARM LDR address form")
        rm = opcode & 15
        if rm == 15 or (writeback and rm == rn):
            self._alignment_trap(pending, "unpredictable ARMv4 register-offset/writeback operands")
        value = self.reg(rm)
        shift = (opcode >> 7) & 31
        kind = (opcode >> 5) & 3
        if kind == 0:  # LSL #0 means no shift.
            return (value << shift) & MASK32
        if kind == 1:  # LSR #0 encodes LSR #32.
            return value >> (shift or 32)
        if kind == 2:  # ASR #0 encodes ASR #32.
            signed = value if value < 0x80000000 else value - 0x100000000
            return (signed >> (shift or 32)) & MASK32
        if shift == 0:  # RRX uses the incoming carry without changing flags.
            return ((pending["cpsr"] & 0x20000000) << 2) | (value >> 1)
        return ror32(value, shift)

    def _decode_arm_load(self, opcode, pending):
        if opcode & 0x0C500000 != 0x04100000:
            self._alignment_trap(pending, "unsupported instruction; only single-word ARM LDR is implemented")
        if not self._condition_passed(opcode >> 28, pending["cpsr"]):
            self._alignment_trap(pending, "backend read from a condition-failed ARM instruction")
        rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
        pre, up, explicit_wb = bool(opcode & 0x1000000), bool(opcode & 0x800000), bool(opcode & 0x200000)
        writeback = not pre or explicit_wb
        if not pre and explicit_wb:
            self._alignment_trap(pending, "LDRT requires user-access permission semantics")
        if writeback and (rn == 15 or rn == rd):
            self._alignment_trap(pending, "unpredictable ARM LDR writeback base/destination")
        base = (pending["pc"] + 8) & MASK32 if rn == 15 else self.reg(rn)
        offset = (self._shifted_offset(opcode, pending, writeback, rn)
                  if opcode & 0x2000000 else opcode & 0xFFF)
        adjusted = (base + offset if up else base - offset) & MASK32
        address = adjusted if pre else base
        return rd, address, (rn, adjusted) if writeback else None, 4

    def _decode_thumb_load(self, opcode, pending):
        writeback = None
        if opcode & 0xF800 == 0x6800:  # LDR Rd,[Rn,#imm5*4]
            rd, rn = opcode & 7, (opcode >> 3) & 7
            address = self.reg(rn) + (((opcode >> 6) & 31) << 2)
        elif opcode & 0xFE00 == 0x5800:  # LDR Rd,[Rn,Rm]
            rd, rn, rm = opcode & 7, (opcode >> 3) & 7, (opcode >> 6) & 7
            address = self.reg(rn) + self.reg(rm)
        elif opcode & 0xF800 == 0x9800:  # LDR Rd,[SP,#imm8*4]
            rd = (opcode >> 8) & 7
            address = self.reg(13) + ((opcode & 0xFF) << 2)
        elif opcode & 0xF800 == 0x4800:  # Literal LDR is architecturally aligned.
            rd = (opcode >> 8) & 7
            address = ((pending["pc"] + 4) & ~3) + ((opcode & 0xFF) << 2)
        else:
            self._alignment_trap(pending, "unsupported Thumb read; LDM/POP/halfword loads are not generic LDR")
        return rd, address & MASK32, writeback, 2

    def _emulate_unaligned_load(self, pending):
        if self.reg(15) != pending["pc"] or self.cpsr != pending["cpsr"]:
            self._alignment_trap(pending, "CPU context changed after the memory-read stop")
        instruction_size = 2 if pending["cpsr"] & 0x20 else 4
        pending["opcode"] = int.from_bytes(self.uc.mem_read(pending["pc"], instruction_size), "little")
        if pending["width"] == 2:
            self._emulate_scoped_halfword(pending)
            return
        if pending["width"] != 4:
            self._alignment_trap(pending, "only unaligned word LDR has a compatibility implementation")
        if instruction_size == 4:
            rd, address, writeback, instruction_size = self._decode_arm_load(pending["opcode"], pending)
        else:
            rd, address, writeback, instruction_size = self._decode_thumb_load(pending["opcode"], pending)
        if address != pending["address"]:
            self._alignment_trap(pending, f"decoded effective address {address:#x} differs from backend access")
        aligned = address & ~3
        try:
            raw = bytes(self.memory_read(aligned, 4))
        except UcError as error:
            self._alignment_trap(pending, f"aligned word cannot be read at {aligned:#x}: {error}")
        if len(raw) != 4:
            self._alignment_trap(pending, "memory reader did not return exactly one word")
        loaded = ror32(int.from_bytes(raw, "little"), (address & 3) * 8)
        if writeback is not None:
            self.set_reg(*writeback)
        if rd == 15:
            # ARMv4T LDR PC does not interwork; only BX changes ARM/Thumb state.
            self.branch(loaded & ~3)
        else:
            self.set_reg(rd, loaded)
            self.branch(((pending["pc"] + instruction_size) & MASK32) | (1 if instruction_size == 2 else 0))
        self.uc.reg_write(UC_ARM_REG_CPSR, pending["cpsr"])
        self.unaligned_loads += 1
        self.last_stop_reason = "arm7_unaligned_ldr"
        self.last_compatibility_event = dict(pending, aligned_address=aligned,
                                              destination=rd, result=loaded,
                                              writeback=writeback, next_pc=self.reg(15))
        self.trace("cpu", "arm7_unaligned_ldr", **self.last_compatibility_event)

    def _emulate_scoped_halfword(self, pending):
        """TENTATIVE policy for a verified firmware packed-byte repair sequence.

        Odd LDRH is architecturally UNPREDICTABLE on ARMv4T. At whitelisted
        flash-copy sites, firmware retains its low byte, loads the next byte,
        and rebuilds a halfword. Choose bytewise little-endian data only there;
        this is not a general claim about the historical CPU's odd LDRH result.
        """
        pc, address, opcode = pending["pc"], pending["address"], pending["opcode"]
        if self.halfword_policy != "bytewise-scoped" or pc not in self.halfword_sites:
            self._alignment_trap(pending, "unaligned halfword is UNPREDICTABLE; no scoped policy for this PC")
        head = opcode == 0x11D210B0
        if pending["cpsr"] & 0x20 or (not head and opcode & 0xFFF00FFF != 0xE1D000B0):
            self._alignment_trap(pending, "scoped policy requires ARM LDRH Rd,[Rn] without writeback")
        rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
        if rn == 15 or rd == 15 or rn == rd or address != self.reg(rn):
            self._alignment_trap(pending, "scoped LDRH has unsupported base/destination operands")
        if not any(base <= address and address + 2 <= base + size
                   for base, size in self.halfword_ram_ranges):
            self._alignment_trap(pending, "scoped halfword source is outside explicitly allowed RAM")
        if head:
            # Odd destination in the same packed NOR writer: the original
            # conditional path retains only the source low byte, shifts it
            # into the high position and fills the other byte with 0xFF.
            expected_head = (0xE3100001, 0x0A000012, 0xE3540002, 0x11D210B0,
                0xE2400001, 0xE24EE001, 0x1A000005, 0xE1DE10B0,
                0xE1A0C401, 0xE2011CFF, 0xE18C1441, 0xE1A01801,
                0xE1A01821, 0xE1891401, 0xE2433001, 0xE1A03803,
                0xE1A01801, 0xE1A01821, 0xE1A03823, 0xE2822001, 0xEA000014)
            try:
                code = bytes(self.uc.mem_read(pc - 12, 4 * len(expected_head)))
                actual = tuple(int.from_bytes(code[i:i + 4], "little")
                               for i in range(0, len(code), 4))
            except UcError as error:
                self._alignment_trap(pending, f"cannot verify packed-byte head instructions: {error}")
            if (actual != expected_head or not self.reg(0) & 1 or self.reg(4) == 2
                    or self.reg(9) != 0xFF or pending["cpsr"] & 0x40000000):
                self._alignment_trap(pending, "configured site does not match the evidenced packed-byte head")
        else:
            try:
                tail = bytes(self.uc.mem_read(pc + 4, 32))
                words = [int.from_bytes(tail[i:i + 4], "little") for i in range(0, 32, 4)]
            except UcError as error:
                self._alignment_trap(pending, f"cannot verify packed-byte repair instructions: {error}")
            scratch = (words[2] >> 12) & 15
            mask_register = (words[4] >> 16) & 15
            expected = [
                0xE3100001 | (rn << 16),                    # TST Rn,#1
                0x0A000005,                                # BEQ past the repair sequence
                0xE20000FF | (rd << 16) | (scratch << 12),  # AND scratch,Rd,#255
                0xE5D00001 | (rn << 16) | (rd << 12),      # LDRB Rd,[Rn,#1]
                0xE0000400 | (mask_register << 16) | (rd << 12) | rd,
                0xE1800000 | (scratch << 16) | (rd << 12) | rd,
                0xE1A00800 | (rd << 12) | rd,              # MOV Rd,Rd,LSL #16
                0xE1A00820 | (rd << 12) | rd,              # MOV Rd,Rd,LSR #16
            ]
            if words != expected or scratch in {rn, rd, 15} or mask_register in {rn, rd, scratch, 15} or self.reg(mask_register) != 0xFF00:
                self._alignment_trap(pending, "configured site does not match the evidenced packed-byte repair")
        try:
            raw = bytes(self.memory_read(address, 2))
        except UcError as error:
            self._alignment_trap(pending, f"scoped halfword RAM read failed: {error}")
        if len(raw) != 2:
            self._alignment_trap(pending, "memory reader did not return exactly one halfword")
        loaded = int.from_bytes(raw, "little")
        self.set_reg(rd, loaded)
        self.branch(pc + 4)
        self.uc.reg_write(UC_ARM_REG_CPSR, pending["cpsr"])
        self.unaligned_halfword_loads += 1
        self.last_stop_reason = "scoped_unaligned_ldrh"
        self.last_compatibility_event = dict(pending, destination=rd, result=loaded,
                                             next_pc=self.reg(15), policy="bytewise-scoped",
                                             confidence="TENTATIVE", pattern_verified=True,
                                             pattern="odd-destination-head" if head else "source-byte-repair")
        self.trace("cpu", "scoped_unaligned_ldrh", **self.last_compatibility_event)

    def _thumb_bx_pc_hook(self, uc, address, size, user):
        # Stop before the backend changes state or fetches a misaligned ARM word.
        self._pending_thumb_bx_pc = dict(pc=address, size=size, cpsr=self.cpsr)
        uc.emu_stop()

    def _emulate_scoped_thumb_bx_pc(self, pending):
        """TENTATIVE word-aligned fetch for one verified interworking thunk.

        ARM ARM A7-33 calls non-word-aligned Thumb BX PC UNPREDICTABLE.
        This is an explicit firmware policy, not a generic BX correction.
        The following original soft-double routine still executes in Unicorn.
        """
        pc = pending["pc"]
        def reject(reason):
            self.last_stop_reason = "unsupported_thumb_bx_pc"
            self.last_compatibility_event = dict(pending, reason=reason)
            self.trace("cpu", "thumb_bx_pc_trap", **self.last_compatibility_event)
            raise Trap(f"Thumb BX PC policy: {reason}; pc={pc:#010x}, cpsr={pending['cpsr']:#010x}")
        if self.thumb_bx_pc_policy != "word-align-scoped" or pc not in self.thumb_bx_pc_sites:
            reject("non-word-aligned Thumb BX PC is UNPREDICTABLE; no scoped policy")
        if (self.reg(15) != pc or self.cpsr != pending["cpsr"]
                or not pending["cpsr"] & 0x20 or pending["size"] != 2 or pc & 3 != 2):
            reject("CPU context does not match the stopped Thumb instruction")
        # PUSH {r2,lr}; BL site; POP r3; STR r2,[r3]; POP r3; BX r3; BX pc.
        wrapper = (0xB504, 0xF000, 0xF804, 0xBC08, 0x601A, 0xBC08, 0x4718, 0x4778)
        # Original ARM entry: zero handling, exponent extraction and normalization.
        body = (0xE1B00080, 0x03310000, 0x01A00060, 0x03A02000,
                0x012FFF1E, 0xE1A02AA0, 0xE1C00A82, 0xE1A00060,
                0xE3320000, 0xE2422C03, 0xE24220FE, 0x0A000006)
        expected = b"".join(word.to_bytes(2, "little") for word in wrapper)
        expected += b"".join(word.to_bytes(4, "little") for word in body)
        try:
            actual = bytes(self.uc.mem_read(pc - 14, len(expected)))
        except UcError as error:
            reject(f"cannot read interworking thunk: {error}")
        if actual != expected:
            reject("configured site does not match the evidenced interworking thunk")
        target = (pc + 4) & ~3
        self.branch(target)
        self.uc.reg_write(UC_ARM_REG_CPSR, pending["cpsr"] & ~0x20)
        self.thumb_bx_pc_branches += 1
        self.last_stop_reason = "scoped_thumb_bx_pc"
        self.last_compatibility_event = dict(pending, next_pc=target,
            policy="word-align-scoped", confidence="TENTATIVE", pattern_verified=True)
        self.trace("cpu", "scoped_thumb_bx_pc", **self.last_compatibility_event)

    def compatibility_snapshot(self):
        return dict(unaligned_word_loads=self.unaligned_loads,
                    unaligned_halfword_loads=self.unaligned_halfword_loads,
                    thumb_bx_pc_policy=self.thumb_bx_pc_policy,
                    thumb_bx_pc_branches=self.thumb_bx_pc_branches,
                    last_event=self.last_compatibility_event)

    def run(self, count):
        if not isinstance(count, int) or count <= 0:
            raise ValueError("CPU instruction quantum must be a positive integer")
        self.last_stop_reason = None
        self._pending_unaligned = None
        self._pending_thumb_bx_pc = None
        try:
            self.uc.emu_start(self.reg(15) | ((self.cpsr >> 5) & 1), 0, count=count)
        except UcError as error:
            if self._pending_unaligned is not None and error.errno in (UC_ERR_READ_UNMAPPED, UC_ERR_READ_PROT):
                # Aborted native byte-spanning access may touch the following
                # page. ARM7 only requires the aligned word; validate that below.
                self._pending_unaligned["discarded_backend_error"] = str(error)
            else:
                # Unicorn rejects unaligned SWP before issuing a memory callback.
                if error.errno == UC_ERR_EXCEPTION and not self.cpsr & 0x20:
                    pc = self.reg(15)
                    try:
                        opcode = int.from_bytes(self.uc.mem_read(pc, 4), "little")
                    except UcError:
                        opcode = 0
                    if opcode & 0x0FB00FF0 == 0x01000090:
                        address = self.reg((opcode >> 16) & 15)
                        if address & 3:
                            self._alignment_trap(dict(pc=pc, address=address, width=4,
                                                      cpsr=self.cpsr, opcode=opcode),
                                                 "unsupported unaligned SWP; backend rejects atomic transfer")
                raise
        if self._pending_thumb_bx_pc is not None:
            pending = self._pending_thumb_bx_pc
            self._pending_thumb_bx_pc = None
            self._emulate_scoped_thumb_bx_pc(pending)
        if self._pending_unaligned is not None:
            pending = self._pending_unaligned
            self._pending_unaligned = None
            self._emulate_unaligned_load(pending)
            # Yield after the completed instruction. The next run starts at its
            # architectural successor; do not restart it or spend another quantum.

    def snapshot(self):
        # Callback restoration compares architectural state; compatibility counters
        # are observational and must not change this snapshot's equality contract.
        return {"registers": [self.reg(i) for i in range(16)], "cpsr": self.cpsr}
