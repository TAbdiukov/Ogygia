import struct
import pytest
from w5200.cpu import UnicornCPU
from w5200.trace import Trap
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import *


@pytest.fixture(params=["python", "native"], autouse=True)
def alignment_backend(request, monkeypatch):
    """Run every CPU regression with each available compatibility hook backend."""
    from w5200.native_hooks import NativeHooks
    if request.param == "native" and not NativeHooks("auto").available:
        pytest.skip("optional native hook DLL has not been built on this host")
    original = UnicornCPU.__init__
    def initialize(self, *args, **kwargs):
        kwargs.setdefault("native_hooks", request.param)
        original(self, *args, **kwargs)
    monkeypatch.setattr(UnicornCPU, "__init__", initialize)

def engine(code=bytes(4)):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    u.mem_map(0x1000,0x2000)
    u.mem_write(0x1000,code)
    return u

def test_firmware_msr_cpsr():
    u=engine(struct.pack('<I',0xE321F0D2))
    u.reg_write(UC_ARM_REG_CPSR,0x13)
    u.emu_start(0x1000,0x1004,count=1)
    assert u.reg_read(UC_ARM_REG_CPSR)&0xff == 0xd2

def test_bx_arm_to_thumb():
    u=engine(struct.pack('<IHH',0xE12FFF10,0x212a,0x46c0))
    u.reg_write(UC_ARM_REG_R0,0x1005)
    u.emu_start(0x1000,0x1008,count=2)
    assert u.reg_read(UC_ARM_REG_R1)==42
    assert u.reg_read(UC_ARM_REG_CPSR)&0x20
    assert u.reg_read(UC_ARM_REG_PC)==0x1006

def test_fiq_banks_context_restore():
    u=engine()
    for mode,value,sp in [(0x13,0x11111111,0x2000),(0x11,0x88888888,0x2800)]:
        u.reg_write(UC_ARM_REG_CPSR,mode)
        u.reg_write(UC_ARM_REG_R8,value)
        u.reg_write(UC_ARM_REG_SP,sp)
    saved=u.context_save()
    for mode in (0x11,0x13):
        u.reg_write(UC_ARM_REG_CPSR,mode)
        u.reg_write(UC_ARM_REG_R8,0)
        u.reg_write(UC_ARM_REG_SP,0)
    u.context_restore(saved)
    assert u.reg_read(UC_ARM_REG_CPSR)&0x1f == 0x11
    for mode,value,sp in [(0x11,0x88888888,0x2800),(0x13,0x11111111,0x2000)]:
        u.reg_write(UC_ARM_REG_CPSR,mode)
        assert u.reg_read(UC_ARM_REG_R8)==value
        assert u.reg_read(UC_ARM_REG_SP)==sp

def wrapper(code, thumb=False, **options):
    cpu = UnicornCPU(**options)
    cpu.uc.mem_map(0x1000, 0x2000)
    cpu.uc.mem_write(0x1000, code)
    cpu.uc.mem_write(0x2000, bytes.fromhex("1122334455667788"))
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    cpu.branch(0x1000 | int(thumb))
    return cpu


@pytest.mark.parametrize("offset,expected", [(1, 0x11443322), (2, 0x22114433), (3, 0x33221144)])
def test_arm7_unaligned_ldr(offset, expected):
    cpu = wrapper(struct.pack("<I", 0xE5901000))  # LDR r1,[r0]
    cpu.set_reg(0, 0x2000 + offset)
    cpu.run(1)
    assert cpu.reg(1) == expected
    assert cpu.reg(15) == 0x1004
    assert cpu.unaligned_loads == 1
    assert cpu.last_compatibility_event["aligned_address"] == 0x2000


def test_raw_backend_behavior_is_exposed_if_compatibility_is_disabled():
    cpu = wrapper(struct.pack("<I", 0xE5901000), arm7_unaligned=False)
    cpu.set_reg(0, 0x2001)
    cpu.run(1)
    assert cpu.reg(1) == 0x55443322
    assert cpu.unaligned_loads == 0


def test_compatibility_yields_once_and_does_not_reexecute_the_load():
    cpu = wrapper(struct.pack("<II", 0xE5901000, 0xE2812001))
    cpu.set_reg(0, 0x2001)
    cpu.set_reg(2, 0xFEED)
    cpu.run(50)
    assert cpu.reg(15) == 0x1004 and cpu.reg(2) == 0xFEED
    assert cpu.last_stop_reason == "arm7_unaligned_ldr"
    cpu.run(1)
    assert cpu.reg(2) == 0x11443323 and cpu.reg(15) == 0x1008
    assert cpu.unaligned_loads == 1


@pytest.mark.parametrize("instruction,base,result_base,expected", [
    (0xE5B01001, 0x2000, 0x2001, 0x11443322),  # LDR r1,[r0,#1]!
    (0xE4901004, 0x2001, 0x2005, 0x11443322),  # LDR r1,[r0],#4
    (0xE5301001, 0x2004, 0x2003, 0x33221144),  # LDR r1,[r0,#-1]!
    (0xE4101002, 0x2003, 0x2001, 0x33221144),  # LDR r1,[r0],#-2
])
def test_arm_pre_post_index_and_writeback(instruction, base, result_base, expected):
    cpu = wrapper(struct.pack("<I", instruction))
    cpu.set_reg(0, base)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xA00000D3)
    cpu.run(1)
    assert cpu.reg(0) == result_base and cpu.reg(1) == expected
    assert cpu.cpsr == 0xA00000D3


@pytest.mark.parametrize("instruction,r0,r2,cpsr,expected", [
    (0xE7901002, 0x2000, 1, 0xD3, 0x11443322),  # [r0,r2]
    (0xE7901082, 0x2000, 1, 0xD3, 0x22114433),  # [r0,r2,LSL #1]
    (0xE79010A2, 0x2000, 3, 0xD3, 0x11443322),  # [r0,r2,LSR #1]
    (0xE7901022, 0x2001, 0xFFFFFFFF, 0xD3, 0x11443322),  # LSR #32
    (0xE71010C2, 0x2001, 0xFFFFFFFD, 0xD3, 0x33221144),  # subtract ASR #1
    (0xE7901042, 0x2002, 0x80000000, 0xD3, 0x11443322),  # ASR #32
    (0xE7901462, 0x2000, 0x100, 0xD3, 0x11443322),  # ROR #8
    (0xE7901062, 0x2000, 3, 0xD3, 0x11443322),  # RRX carry clear
    (0xE7901062, 0x80002000, 2, 0x200000D3, 0x11443322),  # RRX carry + 32-bit wrap
])
def test_arm_shifted_register_addressing(instruction, r0, r2, cpsr, expected):
    cpu = wrapper(struct.pack("<I", instruction))
    cpu.set_reg(0, r0)
    cpu.set_reg(2, r2)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    cpu.run(1)
    assert cpu.reg(1) == expected
    assert cpu.reg(0) == r0 and cpu.reg(2) == r2
    assert cpu.cpsr == cpsr


def test_arm_same_base_destination_without_writeback_is_valid():
    cpu = wrapper(struct.pack("<I", 0xE5900000))
    cpu.set_reg(0, 0x2001)
    cpu.run(1)
    assert cpu.reg(0) == 0x11443322


def test_arm_pc_relative_uses_instruction_address_plus_eight():
    cpu = wrapper(struct.pack("<I", 0xE59F1001))
    cpu.uc.mem_write(0x1008, bytes.fromhex("11223344"))
    cpu.run(1)
    assert cpu.reg(1) == 0x11443322


def test_arm_ldr_pc_aligns_target_without_thumb_interworking():
    cpu = wrapper(struct.pack("<I", 0xE590F000))
    cpu.uc.mem_write(0x2000, bytes.fromhex("00032000"))
    cpu.set_reg(0, 0x2001)
    cpu.run(1)
    assert cpu.reg(15) == 0x2000
    assert not cpu.cpsr & 0x20


def test_false_condition_does_not_read_or_rotate():
    cpu = wrapper(struct.pack("<I", 0x05901000))  # LDREQ r1,[r0], Z clear
    cpu.set_reg(0, 0x2001)
    cpu.set_reg(1, 0xABC)
    cpu.run(1)
    assert cpu.reg(1) == 0xABC and cpu.unaligned_loads == 0
    assert cpu.reg(15) == 0x1004


@pytest.mark.parametrize("instruction,registers,address,expected", [
    (0x6801, {0: 0x2001}, 0x2001, 0x11443322),  # LDR r1,[r0,#0]
    (0x6841, {0: 0x1FFD}, 0x2001, 0x11443322),  # LDR r1,[r0,#4]
    (0x5881, {0: 0x2000, 2: 3}, 0x2003, 0x33221144),  # LDR r1,[r0,r2]
    (0x9900, {13: 0x2002}, 0x2002, 0x22114433),  # LDR r1,[SP,#0]
    (0x9901, {13: 0x1FFD}, 0x2001, 0x11443322),  # LDR r1,[SP,#4]
])
def test_thumb_word_load_forms_preserve_thumb_and_flags(instruction, registers, address, expected):
    cpu = wrapper(struct.pack("<HH", instruction, 0x46C0), thumb=True)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xA00000F3)
    for register, value in registers.items(): cpu.set_reg(register, value)
    cpu.run(1)
    assert cpu.reg(1) == expected and cpu.reg(15) == 0x1002
    assert cpu.cpsr == 0xA00000F3
    assert cpu.last_compatibility_event["address"] == address
    for register, value in registers.items(): assert cpu.reg(register) == value


def test_thumb_literal_load_stays_aligned_and_needs_no_shim():
    cpu = wrapper(struct.pack("<HHI", 0x4900, 0x46C0, 0x12345678), thumb=True)
    cpu.run(1)
    assert cpu.reg(1) == 0x12345678 and cpu.unaligned_loads == 0


@pytest.mark.parametrize("instruction", [0xE8B00006, 0xE1001092, 0xE1D010B0, 0xE4B01004, 0xE5B00001])
def test_unsupported_arm_unaligned_forms_trap_without_generic_rotation(instruction):
    cpu = wrapper(struct.pack("<I", instruction))
    cpu.set_reg(0, 0x2001)
    cpu.set_reg(1, 0xAAAA)
    cpu.set_reg(2, 0xBBBB)
    before = bytes(cpu.uc.mem_read(0x2000, 8))
    with pytest.raises(Trap, match="ARM7 unaligned"):
        cpu.run(1)
    assert cpu.reg(15) == 0x1000
    assert bytes(cpu.uc.mem_read(0x2000, 8)) == before
    assert cpu.unaligned_loads == 0


@pytest.mark.parametrize("instruction,register", [(0xC806, 0), (0xBC02, 13), (0x8801, 0)])
def test_unsupported_thumb_multiple_pop_and_halfword_forms_trap(instruction, register):
    cpu = wrapper(struct.pack("<H", instruction), thumb=True)
    cpu.set_reg(register, 0x2001)
    with pytest.raises(Trap, match="ARM7 unaligned"):
        cpu.run(1)
    assert cpu.reg(15) == 0x1000 and cpu.unaligned_loads == 0


def test_store_commands_remain_visible_to_the_device_bus():
    from unicorn import UC_HOOK_MEM_WRITE
    cpu = wrapper(struct.pack("<I", 0xE1C010B0))  # STRH r1,[r0], NOR commands can be odd.
    cpu.set_reg(0, 0x2555)
    cpu.set_reg(1, 0x55)
    writes = []
    cpu.uc.hook_add(UC_HOOK_MEM_WRITE, lambda u, access, address, size, value, user:
                   writes.append((address, size, value)))
    cpu.run(1)
    assert writes == [(0x2555, 2, 0x55)]
    assert cpu.unaligned_loads == 0


def test_host_read_callback_gets_one_aligned_word_and_traces_result():
    reads, traces = [], []
    def memory_read(address, size):
        reads.append((address, size))
        return bytes.fromhex("11223344")
    cpu = wrapper(struct.pack("<I", 0xE5901000), memory_read=memory_read,
                  trace=lambda category, event, **fields: traces.append((category, event, fields)))
    cpu.set_reg(0, 0x2003)
    cpu.run(1)
    assert reads == [(0x2000, 4)] and cpu.reg(1) == 0x33221144
    assert traces[-1][1] == "arm7_unaligned_ldr"
    assert traces[-1][2]["result"] == 0x33221144


def test_aligned_word_and_byte_access_remain_native():
    for instruction, address, expected in [(0xE5901000, 0x2000, 0x44332211),
                                           (0xE5D01000, 0x2001, 0x22)]:
        cpu = wrapper(struct.pack("<I", instruction))
        cpu.set_reg(0, address)
        cpu.run(1)
        assert cpu.reg(1) == expected and cpu.unaligned_loads == 0


def test_guarded_mmio_load_reads_one_aligned_word_without_duplicate_side_effects():
    cpu = wrapper(struct.pack("<I", 0xE5901000))
    device_reads, suppressed = [], []
    def mmio_read(uc, offset, size, user):
        if cpu.suppress_mmio_read:
            suppressed.append((offset, size))
            return 0
        device_reads.append((offset, size))
        return 0x44332211
    cpu.uc.mmio_map(0x4000, 0x1000, mmio_read, None, None, None)
    cpu.set_reg(0, 0x4001)
    cpu.run(1)
    assert device_reads == [(0, 4)]
    assert suppressed == [(0, 4), (4, 4)]
    assert cpu.reg(1) == 0x11443322 and not cpu.suppress_mmio_read


def test_rotated_read_at_last_mapped_word_does_not_require_next_page():
    cpu = wrapper(struct.pack("<I", 0xE5901000))
    cpu.uc.mem_write(0x2FFC, bytes.fromhex("11223344"))
    cpu.set_reg(0, 0x2FFF)
    cpu.run(1)
    assert cpu.reg(1) == 0x33221144
    assert cpu.last_compatibility_event["aligned_address"] == 0x2FFC


# Original flash-loop instruction roles; bytes are assembled from ISA encodings,
# not loaded from or dependent on a bundled test firmware image.
PACKED_REPAIR = (0xE1D210B0, 0xE3120001, 0x0A000005, 0xE201C0FF,
                 0xE5D21001, 0xE0081401, 0xE18C1001, 0xE1A01801, 0xE1A01821)


def packed_wrapper(**options):
    cpu = wrapper(struct.pack("<9I", *PACKED_REPAIR), **options)
    cpu.set_reg(2, 0x2001)
    cpu.set_reg(8, 0xFF00)
    return cpu


def test_scoped_halfword_policy_executes_original_packed_byte_repair():
    cpu = packed_wrapper(halfword_policy="bytewise-scoped", halfword_sites=[0x1000],
                         halfword_ram_ranges=[(0x2000, 0x1000)])
    before_cpsr = cpu.cpsr
    cpu.run(1)
    assert cpu.reg(1) == 0x3322 and cpu.cpsr == before_cpsr
    assert cpu.reg(15) == 0x1004 and cpu.unaligned_halfword_loads == 1
    assert cpu.last_compatibility_event["confidence"] == "TENTATIVE"
    cpu.run(8)
    assert cpu.reg(1) == 0x3322 and cpu.reg(12) == 0x22
    assert cpu.reg(15) == 0x1024 and cpu.reg(2) == 0x2001


def test_scoped_halfword_policy_defaults_strict_even_at_repair_sequence():
    cpu = packed_wrapper()
    with pytest.raises(Trap, match="no scoped policy"):
        cpu.run(1)


@pytest.mark.parametrize("sites,ranges,mutation", [
    ([0x1004], [(0x2000, 0x1000)], None),
    ([0x1000], [(0x4000, 0x1000)], None),
    ([0x1000], [(0x2000, 0x1000)], "instruction"),
    ([0x1000], [(0x2000, 0x1000)], "mask"),
])
def test_halfword_policy_requires_site_ram_and_live_instruction_evidence(sites, ranges, mutation):
    cpu = packed_wrapper(halfword_policy="bytewise-scoped", halfword_sites=sites,
                         halfword_ram_ranges=ranges)
    if mutation == "instruction": cpu.uc.mem_write(0x100C, struct.pack("<I", 0xE1A00000))
    if mutation == "mask": cpu.set_reg(8, 0xFFFF)
    with pytest.raises(Trap, match="ARM7 unaligned"):
        cpu.run(1)
    assert cpu.reg(15) == 0x1000 and cpu.unaligned_halfword_loads == 0


# Conditional leading-byte path of the same packed NOR writer. ISA encodings
# are synthetic test instructions; no external firmware bytes are bundled.
PACKED_HEAD = (0xE3100001, 0x0A000012, 0xE3540002, 0x11D210B0,
    0xE2400001, 0xE24EE001, 0x1A000005, 0xE1DE10B0,
    0xE1A0C401, 0xE2011CFF, 0xE18C1441, 0xE1A01801,
    0xE1A01821, 0xE1891401, 0xE2433001, 0xE1A03803,
    0xE1A01801, 0xE1A01821, 0xE1A03823, 0xE2822001, 0xEA000014)


def packed_head_wrapper(**options):
    cpu = wrapper(struct.pack('<21I', *PACKED_HEAD), **options)
    cpu.set_reg(0, 0x3001)
    cpu.set_reg(2, 0x2001)
    cpu.set_reg(3, 1)
    cpu.set_reg(4, 1)
    cpu.set_reg(9, 0xFF)
    cpu.set_reg(14, 0x4001)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr & ~0x40000000)
    cpu.branch(0x100C)
    return cpu


@pytest.mark.parametrize('high_byte', [0, 0x33, 0xFF])
def test_packed_head_retains_only_low_source_byte_and_consumes_one_byte(high_byte):
    cpu = packed_head_wrapper(halfword_policy='bytewise-scoped', halfword_sites=[0x100C],
                              halfword_ram_ranges=[(0x2000, 0x1000)])
    cpu.uc.mem_write(0x2001, bytes([0x22, high_byte]))
    flags = cpu.cpsr
    cpu.run(1)
    assert cpu.reg(1) == (high_byte << 8) | 0x22
    assert cpu.reg(15) == 0x1010 and cpu.cpsr == flags
    assert cpu.last_compatibility_event['pattern'] == 'odd-destination-head'
    cpu.run(10)
    assert cpu.reg(1) == 0x22FF
    assert cpu.reg(0) == 0x3000 and cpu.reg(14) == 0x4000
    assert cpu.reg(2) == 0x2002 and cpu.reg(3) == 0
    assert cpu.reg(15) == 0x1050 and cpu.cpsr == flags


@pytest.mark.parametrize('mutation', ['disabled','site','ram','prefix','tail','destination','mode','mask'])
def test_packed_head_requires_configured_site_instruction_and_live_predicates(mutation):
    cpu = packed_head_wrapper(halfword_policy='strict' if mutation=='disabled' else 'bytewise-scoped',
        halfword_sites=[0x1010 if mutation=='site' else 0x100C],
        halfword_ram_ranges=[(0x4000 if mutation=='ram' else 0x2000,0x1000)])
    if mutation=='prefix':cpu.uc.mem_write(0x1000,struct.pack('<I',0xE1A00000))
    if mutation=='tail':cpu.uc.mem_write(0x1044,struct.pack('<I',0xE1A00000))
    if mutation=='destination':cpu.set_reg(0,0x3000)
    if mutation=='mode':cpu.set_reg(4,2)
    if mutation=='mask':cpu.set_reg(9,0)
    with pytest.raises(Trap,match='ARM7 unaligned'):
        cpu.run(1)
    assert cpu.reg(15)==0x100C and cpu.unaligned_halfword_loads==0


def test_packed_head_false_ne_condition_does_not_invoke_compatibility():
    cpu=packed_head_wrapper(halfword_policy='bytewise-scoped',halfword_sites=[0x100C],
                            halfword_ram_ranges=[(0x2000,0x1000)])
    cpu.uc.reg_write(UC_ARM_REG_CPSR,cpu.cpsr|0x40000000)
    cpu.set_reg(1,0x87654321)
    cpu.run(1)
    assert cpu.reg(1)==0x87654321 and cpu.reg(15)==0x1010
    assert cpu.unaligned_halfword_loads==0


# A compact instruction fixture for the observed interworking wrapper and ARM
# exponent-extraction entry. Numeric behavior is tested against external firmware.
THUMB_BX_PC_THUNK = struct.pack('<8H12I',
    0xB504, 0xF000, 0xF804, 0xBC08, 0x601A, 0xBC08, 0x4718, 0x4778,
    0xE1B00080, 0x03310000, 0x01A00060, 0x03A02000, 0x012FFF1E,
    0xE1A02AA0, 0xE1C00A82, 0xE1A00060, 0xE3320000, 0xE2422C03,
    0xE24220FE, 0x0A000006)


def interworking_cpu(**options):
    options.setdefault('thumb_bx_pc_policy', 'word-align-scoped')
    options.setdefault('thumb_bx_pc_sites', [0x100E])
    cpu = wrapper(THUMB_BX_PC_THUNK, **options)
    for register in range(15):
        cpu.set_reg(register, 0x40000000 + register)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xA00000D3)
    cpu.branch(0x100F)
    return cpu


def test_scoped_thumb_bx_pc_changes_only_pc_and_instruction_state_then_yields():
    cpu = interworking_cpu()
    before = cpu.snapshot()
    cpu.run(100)
    assert cpu.snapshot() == dict(registers=before['registers'][:15] + [0x1010],
                                  cpsr=before['cpsr'] & ~0x20)
    assert cpu.thumb_bx_pc_branches == 1
    assert cpu.last_stop_reason == 'scoped_thumb_bx_pc'
    assert cpu.last_compatibility_event['pattern_verified'] is True
    assert cpu.last_compatibility_event['confidence'] == 'TENTATIVE'
    # The original ARM MOVS executes on the following quantum, exactly once.
    cpu.run(1)
    assert cpu.reg(0) == 0x80000000 and cpu.reg(15) == 0x1014
    assert cpu.thumb_bx_pc_branches == 1


@pytest.mark.parametrize('offset', [0, 4, 12, 14, 16, 60])
def test_scoped_thumb_bx_pc_rejects_changed_wrapper_or_arm_entry(offset):
    cpu = interworking_cpu()
    code = bytearray(THUMB_BX_PC_THUNK)
    code[offset] ^= 1
    cpu.uc.mem_write(0x1000, bytes(code))
    before = cpu.snapshot()
    # Invoke validation on a stopped instruction to test all signature bytes,
    # including an opcode that the native decoder itself might reject.
    with pytest.raises(Trap, match='evidenced interworking thunk'):
        cpu._emulate_scoped_thumb_bx_pc(dict(pc=0x100E, size=2, cpsr=cpu.cpsr))
    assert cpu.snapshot() == before
    assert cpu.thumb_bx_pc_branches == 0


def test_scoped_thumb_bx_pc_strict_policy_stops_without_changing_state():
    cpu = interworking_cpu(thumb_bx_pc_policy='strict')
    before = cpu.snapshot()
    with pytest.raises(Trap, match='UNPREDICTABLE; no scoped policy'):
        cpu.run(1)
    assert cpu.snapshot() == before and cpu.thumb_bx_pc_branches == 0


def test_unlisted_thumb_bx_pc_is_not_silently_word_aligned():
    cpu = interworking_cpu(thumb_bx_pc_sites=[])
    before = cpu.cpsr
    cpu.run(1)
    assert cpu.reg(15) == 0x1012 and cpu.cpsr == before & ~0x20
    assert cpu.thumb_bx_pc_branches == 0
    assert cpu.last_compatibility_event is None


@pytest.mark.parametrize('change', ['pc', 'cpsr', 'size', 'arm'])
def test_scoped_thumb_bx_pc_rejects_changed_stop_context(change):
    cpu = interworking_cpu()
    pending = dict(pc=0x100E, cpsr=cpu.cpsr, size=2)
    if change == 'pc': cpu.branch(0x100B)
    elif change == 'cpsr': pending['cpsr'] ^= 0x80000000
    elif change == 'size': pending['size'] = 4
    else:
        cpu.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr & ~0x20)
        pending['cpsr'] = cpu.cpsr
    before = cpu.snapshot()
    with pytest.raises(Trap, match='context does not match'):
        cpu._emulate_scoped_thumb_bx_pc(pending)
    assert cpu.snapshot() == before and cpu.thumb_bx_pc_branches == 0


@pytest.mark.parametrize('site', [0, 0x1000, 0x1001, -2, True, 0xFFFFFFFE])
def test_invalid_scoped_thumb_bx_pc_site_is_rejected(site):
    with pytest.raises(ValueError, match='Thumb BX PC sites'):
        UnicornCPU(thumb_bx_pc_sites=[site])


def test_invalid_instruction_elsewhere_remains_a_backend_error():
    from unicorn import UcError, UC_ERR_INSN_INVALID
    cpu = interworking_cpu()
    cpu.uc.mem_write(0x1100, struct.pack('<I', 0xE7F000F0))
    cpu.branch(0x1100)
    with pytest.raises(UcError) as caught:
        cpu.run(1)
    assert caught.value.errno == UC_ERR_INSN_INVALID
    assert cpu.thumb_bx_pc_branches == 0
