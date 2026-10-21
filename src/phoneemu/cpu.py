"""Replaceable ARM backend with explicit ARM7 compatibility checks.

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
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_ERR_EXCEPTION, UC_ERR_READ_UNMAPPED, UC_ERR_READ_PROT, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN, UC_HOOK_INTR, UC_HOOK_INSN_INVALID
from unicorn.arm_const import *
from dataclasses import dataclass, asdict
from typing import Protocol
import ctypes
from unicorn.unicorn_py3 import unicorn as binding

from .errors import Trap
from .native_hooks import NativeHooks

REGS = [UC_ARM_REG_R0 + n for n in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC]
MASK32 = 0xFFFFFFFF
_EXCEPTIONS = {
    'undefined': (0x1B, 0x04), 'swi': (0x13, 0x08),
    'prefetch_abort': (0x17, 0x0C), 'data_abort': (0x17, 0x10),
    'irq': (0x12, 0x18), 'fiq': (0x11, 0x1C),
}


def ror32(value, amount):
    amount &= 31
    return ((value >> amount) | (value << ((32 - amount) & 31))) & MASK32


_BACKEND_MODELS = {
    "TI925T": (UC_CPU_ARM_TI925T, "ARMv4T"),
    "ARM926": (UC_CPU_ARM_926, "ARMv5TEJ"),
}


@dataclass(frozen=True)
class CPUModel:
    """CPU selection and board clock metadata, independent of firmware bytes.

    clock_hz records a known nominal hardware frequency; Unicorn instruction
    quanta and host timer delivery are not cycle-accurate clock emulation.
    """
    backend_model: str = "TI925T"
    endianness: str = "little"
    clock_hz: int | None = None
    architecture: str | None = None

    def __post_init__(self):
        if not isinstance(self.backend_model, str) or self.backend_model not in _BACKEND_MODELS:
            raise ValueError("Unsupported CPU backend model; choose TI925T or ARM926")
        expected = _BACKEND_MODELS[self.backend_model][1]
        if self.architecture is not None and self.architecture != expected:
            raise ValueError(f"CPU architecture must match {self.backend_model}: {expected}")
        object.__setattr__(self, "architecture", expected)
        if self.endianness not in {"little", "big"}:
            raise ValueError("CPU endianness must be little or big")
        if self.clock_hz is not None and (type(self.clock_hz) is not int or self.clock_hz <= 0):
            raise ValueError("CPU clock_hz must be a positive integer or None when unknown")


@dataclass(frozen=True)
class BackendCapabilities:
    """Capabilities actually supplied by this execution adapter."""
    backend: str = "unicorn"
    address_bits: int = 32
    arm: bool = True
    thumb: bool = True
    banked_context: bool = True
    endianness: tuple[str, ...] = ("little", "big")
    cycle_accurate: bool = False
    cache_emulation: bool = False
    arm7_unaligned_endianness: tuple[str, ...] = ("little",)
    limitations: tuple[str, ...] = (
        "Nominal frequency is metadata; instruction quanta are not CPU cycles.",
        "Memory is directly mapped; no modeled instruction/data cache latency or coherence.",
        "ARM7 unaligned compatibility and scoped instruction exceptions support little endian only.",
        "The selected Unicorn instruction set is not independent ARM7 silicon conformance checking.",
    )


@dataclass(frozen=True)
class ResetState:
    """Board-selected architectural state before loading or parsing firmware.

    None entries preserve the fresh backend register value. cpsr=None retains
    the backend's initial flags after selecting privileged ARM reset execution,
    preserving historical behavior without seeding a firmware-installed CPSR.
    The 16 entries are r0..r12, sp, lr, pc. A Thumb reset uses an even PC and
    CPSR.T; unlike branch(), reset does not infer execution state from PC bit 0.
    """
    cpsr: int | None = None
    registers: tuple[int | None, ...] = (None,) * 16

    def __post_init__(self):
        registers = tuple(self.registers)
        object.__setattr__(self, "registers", registers)
        if len(registers) != 16 or any(value is not None and
                (type(value) is not int or not 0 <= value <= MASK32) for value in registers):
            raise ValueError("Reset registers must contain 16 unsigned 32-bit values or None")
        if self.cpsr is not None:
            if type(self.cpsr) is not int or not 0 <= self.cpsr <= MASK32:
                raise ValueError("Reset CPSR must be an unsigned 32-bit value or None")
            if self.cpsr & 0x1F not in {0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F}:
                raise ValueError("Reset CPSR selects an unsupported ARM processor mode")
            if self.cpsr & (1 << 24):
                raise ValueError("Reset Jazelle execution is not supported")
        pc = registers[15]
        alignment = 2 if self.cpsr is not None and self.cpsr & 0x20 else 4
        if pc is not None and pc % alignment:
            raise ValueError("Reset PC must align with the explicit ARM or Thumb state")


class InstructionPolicy(Protocol):
    """A phone model authorizes exceptions using its own firmware evidence."""
    def validate_halfword(self, cpu, pending): ...
    def validate_thumb_bx_pc(self, cpu, pending, reject): ...


class UnicornCPU:
    capabilities = BackendCapabilities()

    def __init__(self, model="TI925T", *, reset_state=None, arm7_unaligned=None,
                 trace=None, memory_read=None, halfword_policy="strict", halfword_sites=(),
                 halfword_ram_ranges=(), native_hooks="auto", thumb_bx_pc_policy="strict",
                 thumb_bx_pc_sites=(), instruction_policy=None):
        self.model = CPUModel(model) if isinstance(model, str) else model
        if not isinstance(self.model, CPUModel):
            raise ValueError("CPU model must be a CPUModel descriptor or supported backend name")
        if arm7_unaligned is None:
            arm7_unaligned = self.model.architecture == "ARMv4T"
        if type(arm7_unaligned) is not bool:
            raise ValueError("arm7_unaligned must be a boolean")
        if arm7_unaligned and self.model.endianness not in self.capabilities.arm7_unaligned_endianness:
            raise ValueError("ARM7 unaligned compatibility only supports little endian; "
                             "set arm7_unaligned=False for the big-endian backend")
        self.arm7_unaligned = arm7_unaligned
        mode = UC_MODE_ARM | (UC_MODE_BIG_ENDIAN if self.model.endianness == "big" else 0)
        self.uc = Uc(UC_ARCH_ARM, mode)
        # Fixed ARM registers need neither generic binding type selection nor
        # fresh ctypes allocations. These are argument buffers only: every
        # observation still reads the live backend, including banked SP/LR.
        self._register_value = ctypes.c_uint32()
        self._register_pointer = ctypes.byref(self._register_value)
        self._snapshot_ids = (ctypes.c_int * 17)(*REGS, UC_ARM_REG_CPSR)
        self._snapshot_values = tuple(ctypes.c_uint32() for _ in range(17))
        self._snapshot_pointers = (ctypes.c_void_p * 17)(
            *(ctypes.addressof(value) for value in self._snapshot_values))
        # Fixed-width ARM registers used together by bus diagnostics. Reuse
        # the C API's argument buffers, never the register values: each call
        # below still reads the current architectural PC and full CPSR.
        self._position_ids = (ctypes.c_int * 2)(UC_ARM_REG_PC, UC_ARM_REG_CPSR)
        self._position_values = (ctypes.c_uint32(), ctypes.c_uint32())
        self._position_pointers = (ctypes.c_void_p * 2)(
            *(ctypes.addressof(value) for value in self._position_values))
        self.uc.ctl_set_cpu_model(_BACKEND_MODELS[self.model.backend_model][0])
        # Preserve backend privileged reset state; do not apply firmware's CPSR.
        if self.cpsr & 0x1F == 0x10:
            self.uc.reg_write(UC_ARM_REG_CPSR, (self.cpsr & ~0x1F) | 0x13)
        if self.cpsr & 0x20:
            self.uc.reg_write(UC_ARM_REG_CPSR, self.cpsr & ~0x20)
        self._power_on_context = self.uc.context_save()
        self.trace = trace or (lambda *args, **kwargs: None)
        self.memory_read = memory_read or self.uc.mem_read
        self.unaligned_loads = 0
        self.unaligned_halfword_loads = 0
        self.thumb_bx_pc_branches = 0
        self._pending_thumb_bx_pc = None
        self._pending_unaligned = None
        self.last_compatibility_event = None
        self.last_stop_reason = None
        self._exception_hooks = []
        self._pending_exception = None
        self.last_exception = None
        self.thumb_bx_pc_hooks = []
        self.configure_compatibility(halfword_policy=halfword_policy,
            halfword_sites=halfword_sites, halfword_ram_ranges=halfword_ram_ranges,
            thumb_bx_pc_policy=thumb_bx_pc_policy, thumb_bx_pc_sites=thumb_bx_pc_sites,
            instruction_policy=instruction_policy)
        self.native_hooks = NativeHooks(native_hooks)
        self.alignment_hook = None
        if arm7_unaligned:
            self.alignment_hook = self.native_hooks.alignment_hook(self.uc, self._memory_read_hook)
        self.reset(reset_state)

    def reset(self, state=None):
        """Restore pristine banked CPU state, preserving mapped RAM and hooks."""
        state = ResetState() if state is None else state
        if not isinstance(state, ResetState):
            raise ValueError("CPU reset state must be a ResetState")
        if state.cpsr is not None and bool(state.cpsr & 0x200) != (self.model.endianness == "big"):
            raise ValueError("Reset CPSR endian bit must match the selected CPU endianness")
        self.uc.context_restore(self._power_on_context)
        if state.cpsr is not None:
            self.uc.reg_write(UC_ARM_REG_CPSR, state.cpsr)
        for register, value in enumerate(state.registers):
            if value is not None:
                self.set_reg(register, value)
        # Writing PC through Unicorn may clear T for an even address. Reset state
        # selects T explicitly rather than adopting branch-address conventions.
        if state.cpsr is not None:
            self.uc.reg_write(UC_ARM_REG_CPSR, state.cpsr)
        self.reset_state = state
        self.initial_cpsr = self.cpsr
        self._pending_thumb_bx_pc = None
        self._pending_unaligned = None
        self.last_compatibility_event = None
        self.last_stop_reason = None
        self.unaligned_loads = 0
        self.unaligned_halfword_loads = 0
        self.thumb_bx_pc_branches = 0
        self._pending_exception = None
        self.last_exception = None

    def configure_compatibility(self, *, halfword_policy="strict", halfword_sites=(),
            halfword_ram_ranges=(), thumb_bx_pc_policy="strict", thumb_bx_pc_sites=(),
            instruction_policy=None):
        """Install resolved instruction sites after parsing the external image.

        No image offsets or firmware signatures live in the shared backend.
        Validation completes before existing hook/site configuration is changed.
        """
        if halfword_policy not in {"strict", "bytewise-scoped"}:
            raise ValueError("halfword_policy must be strict or bytewise-scoped")
        halfword_sites = frozenset(halfword_sites)
        if any(type(pc) is not int or not 0 <= pc <= MASK32 or pc & 3 for pc in halfword_sites):
            raise ValueError("Halfword policy sites must be aligned ARM instruction addresses")
        halfword_ram_ranges = tuple(tuple(region) for region in halfword_ram_ranges)
        if any(len(region) != 2 or not all(type(v) is int for v in region)
               or region[0] < 0 or region[1] <= 0 or sum(region) > 0x100000000
               for region in halfword_ram_ranges):
            raise ValueError("Halfword policy ranges must be valid guest RAM extents")
        if thumb_bx_pc_policy not in {"strict", "word-align-scoped"}:
            raise ValueError("thumb_bx_pc_policy must be strict or word-align-scoped")
        thumb_bx_pc_sites = frozenset(thumb_bx_pc_sites)
        if any(type(pc) is not int or not 14 <= pc <= MASK32 - 50 or pc & 3 != 2
               for pc in thumb_bx_pc_sites):
            raise ValueError("Thumb BX PC sites must be halfword-aligned non-word-aligned addresses")
        if self.model.endianness != "little" and (halfword_policy != "strict" or
                thumb_bx_pc_policy != "strict" or halfword_sites or thumb_bx_pc_sites):
            raise ValueError("Scoped instruction compatibility only supports little endian")
        if instruction_policy is not None and not all(callable(getattr(instruction_policy, name, None))
                for name in ("validate_halfword", "validate_thumb_bx_pc")):
            raise ValueError("Instruction policy must implement both scoped validators")
        hooks = [self.uc.hook_add(UC_HOOK_CODE, self._thumb_bx_pc_hook, begin=pc, end=pc)
                 for pc in sorted(thumb_bx_pc_sites)]
        for handle in self.thumb_bx_pc_hooks:
            self.uc.hook_del(handle)
        self.halfword_policy = halfword_policy
        self.halfword_sites = halfword_sites
        self.halfword_ram_ranges = halfword_ram_ranges
        self.thumb_bx_pc_policy = thumb_bx_pc_policy
        self.thumb_bx_pc_sites = thumb_bx_pc_sites
        self.instruction_policy = instruction_policy
        self.thumb_bx_pc_hooks = hooks

    def hardware_snapshot(self):
        return {"model": asdict(self.model), "capabilities": asdict(self.capabilities),
                "reset_state": asdict(self.reset_state), "initial_cpsr": self.initial_cpsr}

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
    def cpsr(self): return self._read_register(UC_ARM_REG_CPSR)

    def _read_register(self, register):
        error = binding.uclib.uc_reg_read(self.uc._uch, register, self._register_pointer)
        if error:
            raise UcError(error, register)
        return self._register_value.value
    def execution_position(self):
        """Read (PC, CPSR) together without per-poll binding allocations.

        Like guest execution, this reader is owned by the CPU's host thread.
        The backend batch read cannot enter guest callbacks; returned Python
        integers remain independent of the reusable argument buffers.
        """
        error = binding.uclib.uc_reg_read_batch(self.uc._uch, self._position_ids,
                                              self._position_pointers, 2)
        if error:
            raise UcError(error)
        return self._position_values[0].value, self._position_values[1].value

    def reg(self, n): return self._read_register(REGS[n])
    def set_reg(self, n, v): self.uc.reg_write(REGS[n], v & MASK32)
    def branch(self, address):
        self.uc.reg_write(UC_ARM_REG_CPSR, (self.cpsr & ~0x20) | ((address & 1) << 5))
        self.uc.reg_write(UC_ARM_REG_PC, address)
    def return_call(self, result=0):
        self.set_reg(0, result)
        self.branch(self.reg(14))
    def save(self): return self.uc.context_save()
    def restore(self, context): self.uc.context_restore(context)

    def take_exception(self, kind, *, instruction_address=None, vector_base=0):
        """Enter a real ARM exception between guest instructions.

        For IRQ/FIQ the current PC is the *next* instruction to execute. For
        synchronous exceptions instruction_address identifies the faulting/SWI
        instruction and defaults to the current PC. The backend retains banked
        SP/LR/SPSR; firmware performs dispatch and exception return itself.
        Masked IRQ/FIQ return False without changing CPU state. No device source
        is selected or acknowledged by this vendor-neutral operation.
        """
        if kind not in _EXCEPTIONS:
            raise ValueError('Unsupported ARM exception kind')
        if (type(vector_base) is not int or vector_base < 0 or vector_base & 31
                or vector_base > MASK32 - 31):
            raise ValueError('Exception vector base must be aligned to 32 bytes')
        saved_cpsr = self.cpsr
        pc = self.reg(15) if instruction_address is None else instruction_address
        alignment = 2 if saved_cpsr & 0x20 else 4
        if type(pc) is not int or not 0 <= pc <= MASK32 or pc % alignment:
            raise ValueError('Exception instruction address must match ARM/Thumb alignment')
        if kind in {'irq', 'fiq'} and saved_cpsr & (0x80 if kind == 'irq' else 0x40):
            return False
        mode, offset = _EXCEPTIONS[kind]
        advance = alignment if kind in {'swi', 'undefined'} else 8 if kind == 'data_abort' else 4
        link = (pc + advance) & MASK32
        entry_cpsr = (saved_cpsr & ~0x3F) | mode | 0x80
        if kind == 'fiq':
            entry_cpsr |= 0x40
        self.uc.reg_write(UC_ARM_REG_CPSR, entry_cpsr)
        self.uc.reg_write(UC_ARM_REG_SPSR, saved_cpsr)
        self.set_reg(14, link)
        self.set_reg(15, vector_base + offset)
        self.last_exception = dict(kind=kind, pc=pc, saved_cpsr=saved_cpsr,
            cpsr=self.cpsr, lr=link, vector=vector_base + offset)
        self.trace('exception', 'entry', **self.last_exception)
        return True

    def enable_exception_vectors(self, vector_base=0):
        """Opt into native SWI/undefined vector dispatch for a bare-metal board.

        Existing machines retain their current synchronous-exception behavior
        until explicitly enabled. IRQ/FIQ remain board-injected. Abort routing
        also remains a board bus decision through take_exception().
        """
        if (type(vector_base) is not int or vector_base < 0 or vector_base & 31
                or vector_base > MASK32 - 31):
            raise ValueError('Exception vector base must be aligned to 32 bytes')
        for hook in self._exception_hooks:
            self.uc.hook_del(hook)
        def interrupt(uc, number, user):
            if number != 2:
                self._pending_exception = ('unsupported', self.reg(15), number)
            else:
                # Unicorn reports SWI after advancing past its ARM/Thumb opcode.
                size = 2 if self.cpsr & 0x20 else 4
                self._pending_exception = ('swi', (self.reg(15) - size) & MASK32, vector_base)
            uc.emu_stop()
        def undefined(uc, user):
            self._pending_exception = ('undefined', self.reg(15), vector_base)
            uc.emu_stop()
            return True
        self._exception_hooks = [self.uc.hook_add(UC_HOOK_INTR, interrupt),
                                 self.uc.hook_add(UC_HOOK_INSN_INVALID, undefined)]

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
        """A model may authorize bytewise data at a verified instruction site.

        Odd LDRH is architecturally UNPREDICTABLE on ARMv4T. The supplied
        instruction policy owns the exact opcode and operand evidence; this
        operation makes no general claim about historical odd LDRH results.
        """
        pc, address, opcode = pending["pc"], pending["address"], pending["opcode"]
        if self.halfword_policy != "bytewise-scoped" or pc not in self.halfword_sites:
            self._alignment_trap(pending, "unaligned halfword is UNPREDICTABLE; no scoped policy for this PC")
        if self.instruction_policy is None:
            self._alignment_trap(pending, "no instruction policy supplied by the phone model")
        pattern = self.instruction_policy.validate_halfword(self, pending)
        rd = (opcode >> 12) & 15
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
                                             pattern=pattern)
        self.trace("cpu", "scoped_unaligned_ldrh", **self.last_compatibility_event)

    def _thumb_bx_pc_hook(self, uc, address, size, user):
        # Stop before the backend changes state or fetches a misaligned ARM word.
        self._pending_thumb_bx_pc = dict(pc=address, size=size, cpsr=self.cpsr)
        uc.emu_stop()

    def _emulate_scoped_thumb_bx_pc(self, pending):
        """TENTATIVE word-aligned fetch authorized by a model instruction policy.

        ARM ARM A7-33 calls non-word-aligned Thumb BX PC UNPREDICTABLE.
        This is an explicit firmware policy, not a generic BX correction.
        Execution continues through original guest instructions in Unicorn.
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
        if self.instruction_policy is None:
            reject("no instruction policy supplied by the phone model")
        self.instruction_policy.validate_thumb_bx_pc(self, pending, reject)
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
        meter = getattr(self, 'work_meter', None)
        if meter is None:
            return self._execute(count)
        if type(count) is not int or count <= 0:
            raise ValueError('CPU instruction quantum must be a positive integer')
        meter.begin(count)
        error = None
        try:
            return self._execute(count)
        except BaseException as exc:
            error = exc
            raise
        finally:
            meter.finish(error)

    def _execute(self, count):
        if not isinstance(count, int) or count <= 0:
            raise ValueError("CPU instruction quantum must be a positive integer")
        self.last_stop_reason = None
        self._pending_unaligned = None
        self._pending_thumb_bx_pc = None
        self._pending_exception = None
        try:
            # Zero is a real ARM reset/vector address, not a stop sentinel.
            # Unicorn accepts the exclusive end of the 32-bit address space.
            pc, cpsr = self.execution_position()
            self.uc.emu_start(pc | ((cpsr >> 5) & 1), 1 << 32, count=count)
        except UcError as error:
            if self._pending_unaligned is not None and error.errno in (UC_ERR_READ_UNMAPPED, UC_ERR_READ_PROT):
                # Aborted native byte-spanning access may touch the following
                # page. ARM7 only requires the aligned word; validate that below.
                self._pending_unaligned["discarded_backend_error"] = str(error)
            else:
                # Unicorn rejects unaligned SWP before issuing a memory callback.
                if self.arm7_unaligned and error.errno == UC_ERR_EXCEPTION and not self.cpsr & 0x20:
                    pc = self.reg(15)
                    try:
                        opcode = int.from_bytes(self.uc.mem_read(pc, 4), self.model.endianness)
                    except UcError:
                        opcode = 0
                    if opcode & 0x0FB00FF0 == 0x01000090:
                        address = self.reg((opcode >> 16) & 15)
                        if address & 3:
                            self._alignment_trap(dict(pc=pc, address=address, width=4,
                                                      cpsr=self.cpsr, opcode=opcode),
                                                 "unsupported unaligned SWP; backend rejects atomic transfer")
                raise
        if self._pending_exception is not None:
            kind, pc, vector_base = self._pending_exception
            self._pending_exception = None
            if kind == 'unsupported':
                raise Trap(f'Unsupported backend exception {vector_base} at {pc:#010x}')
            self.take_exception(kind, instruction_address=pc, vector_base=vector_base)
            self.last_stop_reason = 'exception_entry'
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
        error = binding.uclib.uc_reg_read_batch(self.uc._uch, self._snapshot_ids,
                                              self._snapshot_pointers, 17)
        if error:
            raise UcError(error)
        return {"registers": [value.value for value in self._snapshot_values[:16]],
                "cpsr": self._snapshot_values[16].value}
