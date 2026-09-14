"""Vendor-neutral CPU/reset contracts using synthetic instructions only."""
from dataclasses import asdict
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR
from phoneemu.cpu import CPUModel, ResetState, UnicornCPU
from phoneemu.errors import Trap
from phoneemu.firmware import parse_bif


def cpu(**options):
    return UnicornCPU(native_hooks="python", **options)


def registers(**values):
    result = [None] * 16
    for name, value in values.items():
        result[int(name.removeprefix("r"))] = value
    return tuple(result)


def test_cpu_can_reset_before_an_invalid_container_is_parsed():
    machine_cpu = cpu(reset_state=ResetState(cpsr=0x13,
        registers=registers(r0=0xAA, r13=0x8000, r15=0x1000)))
    original = machine_cpu.snapshot()
    with pytest.raises(ValueError, match="BIF"):
        parse_bif(b"not firmware")
    assert machine_cpu.snapshot() == original
    assert original["registers"][13] == 0x8000
    assert original["cpsr"] == 0x13  # No firmware boot value was installed.


def test_default_reset_preserves_fresh_backend_state_without_firmware_cpsr():
    machine_cpu = cpu()
    pristine = machine_cpu.snapshot()
    assert pristine["cpsr"] != 0xD3
    assert pristine["cpsr"] & 0x1F == 0x13
    assert not pristine["cpsr"] & 0x20
    machine_cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    machine_cpu.set_reg(0, 0xAABBCCDD)
    machine_cpu.branch(0x4001)
    machine_cpu.reset()
    assert machine_cpu.snapshot() == pristine


def test_reset_restores_banked_registers_but_preserves_mapped_memory_and_hooks():
    machine_cpu = cpu()
    machine_cpu.uc.mem_map(0x1000, 0x2000)
    machine_cpu.uc.mem_write(0x1000, (0xE3A0102A).to_bytes(4, "little"))
    machine_cpu.uc.mem_write(0x2000, b"RAM!")
    for mode in (0x11, 0x12, 0x13):
        machine_cpu.uc.reg_write(UC_ARM_REG_CPSR, mode)
        machine_cpu.set_reg(13, 0x2340 + mode)
        machine_cpu.uc.reg_write(UC_ARM_REG_SPSR, 0xF0000013)
    machine_cpu.reset(ResetState(cpsr=0x13, registers=registers(r15=0x1000)))
    assert bytes(machine_cpu.uc.mem_read(0x2000, 4)) == b"RAM!"
    for mode in (0x11, 0x12, 0x13):
        machine_cpu.uc.reg_write(UC_ARM_REG_CPSR, mode)
        assert machine_cpu.reg(13) == 0
        assert machine_cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0
    machine_cpu.run(1)
    assert machine_cpu.reg(1) == 42


@pytest.mark.parametrize("endianness,value", [("little", 0x78563412), ("big", 0x12345678)])
def test_actual_arm_load_uses_selected_endianness(endianness, value):
    machine_cpu = cpu(model=CPUModel(endianness=endianness), arm7_unaligned=False)
    machine_cpu.uc.mem_map(0x1000, 0x2000)
    machine_cpu.uc.mem_write(0x1000, (0xE5901000).to_bytes(4, endianness))
    machine_cpu.uc.mem_write(0x2000, bytes.fromhex("12345678"))
    machine_cpu.set_reg(0, 0x2000)
    machine_cpu.branch(0x1000)
    machine_cpu.run(1)
    assert machine_cpu.reg(1) == value


@pytest.mark.parametrize("endianness,cpsr", [("little", 0x33), ("big", 0x233)])
def test_explicit_thumb_reset_uses_cpsr_without_pc_tag(endianness, cpsr):
    machine_cpu = cpu(model=CPUModel(endianness=endianness), arm7_unaligned=False,
        reset_state=ResetState(cpsr=cpsr, registers=registers(r15=0x1000)))
    machine_cpu.uc.mem_map(0x1000, 0x1000)
    machine_cpu.uc.mem_write(0x1000, (0x212A).to_bytes(2, endianness))
    assert machine_cpu.reg(15) == 0x1000
    assert machine_cpu.cpsr == cpsr
    machine_cpu.run(1)
    assert machine_cpu.reg(1) == 42
    assert machine_cpu.reg(15) == 0x1002


def test_clock_is_optional_metadata_and_does_not_change_execution_budget():
    snapshots = []
    for frequency in (None, 13_000_000, 104_000_000):
        machine_cpu = cpu(model=CPUModel(clock_hz=frequency))
        machine_cpu.uc.mem_map(0x1000, 0x1000)
        machine_cpu.uc.mem_write(0x1000,
            (0xE2800001).to_bytes(4, "little") + (0xEAFFFFFD).to_bytes(4, "little"))
        machine_cpu.branch(0x1000)
        machine_cpu.run(10)
        snapshots.append(machine_cpu.snapshot())
        assert machine_cpu.hardware_snapshot()["model"]["clock_hz"] == frequency
        assert not machine_cpu.capabilities.cycle_accurate
        assert not machine_cpu.capabilities.cache_emulation
    assert snapshots[0] == snapshots[1] == snapshots[2]
    assert snapshots[0]["registers"][0] == 5


def test_backend_descriptors_do_not_claim_arm7_for_arm926():
    assert CPUModel().architecture == "ARMv4T"
    arm926 = cpu(model=CPUModel(backend_model="ARM926"))
    assert arm926.model.architecture == "ARMv5TEJ"
    assert arm926.alignment_hook is None
    assert asdict(arm926.capabilities)["address_bits"] == 32


@pytest.mark.parametrize("options,match", [
    ({"backend_model": "ARM7"}, "backend model"),
    ({"backend_model": []}, "backend model"),
    ({"endianness": "mixed"}, "endianness"),
    ({"clock_hz": 0}, "clock_hz"),
    ({"clock_hz": -1}, "clock_hz"),
    ({"clock_hz": True}, "clock_hz"),
    ({"clock_hz": 1.5}, "clock_hz"),
    ({"backend_model": "ARM926", "architecture": "ARMv4T"}, "architecture"),
])
def test_invalid_cpu_descriptors_fail_clearly(options, match):
    with pytest.raises(ValueError, match=match):
        CPUModel(**options)


@pytest.mark.parametrize("options,match", [
    ({"cpsr": 0}, "mode"), ({"cpsr": -1}, "CPSR"),
    ({"cpsr": True}, "CPSR"), ({"cpsr": 0x01000013}, "Jazelle"),
    ({"registers": (0,) * 15}, "16"),
    ({"registers": registers(r1=-1)}, "32-bit"),
    ({"registers": registers(r0=True)}, "32-bit"),
    ({"registers": registers(r15=0x1002)}, "PC"),
    ({"cpsr": 0x33, "registers": registers(r15=0x1001)}, "PC"),
])
def test_invalid_reset_state_is_rejected(options, match):
    with pytest.raises(ValueError, match=match):
        ResetState(**options)


def test_invalid_reset_does_not_mutate_existing_cpu_context():
    machine_cpu = cpu()
    machine_cpu.set_reg(0, 42)
    before = machine_cpu.snapshot()
    with pytest.raises(ValueError, match="endian bit"):
        machine_cpu.reset(ResetState(cpsr=0x213))
    assert machine_cpu.snapshot() == before


def test_big_endian_rejects_unimplemented_arm7_and_scoped_exceptions():
    with pytest.raises(ValueError, match="ARM7 unaligned"):
        cpu(model=CPUModel(endianness="big"))
    machine_cpu = cpu(model=CPUModel(endianness="big"), arm7_unaligned=False)
    with pytest.raises(ValueError, match="Scoped instruction"):
        machine_cpu.configure_compatibility(halfword_policy="bytewise-scoped")


def test_compatibility_can_be_installed_after_cpu_reset_and_reconfigured_atomically():
    machine_cpu = cpu()
    pristine = machine_cpu.snapshot()
    machine_cpu.configure_compatibility(halfword_sites=[0x2000],
        halfword_ram_ranges=[(0x8000, 0x1000)], thumb_bx_pc_sites=[0x100E])
    handle = machine_cpu.thumb_bx_pc_hooks[0]
    with pytest.raises(ValueError, match="aligned"):
        machine_cpu.configure_compatibility(halfword_sites=[0x2001])
    assert machine_cpu.halfword_sites == {0x2000}
    assert machine_cpu.thumb_bx_pc_hooks == [handle]
    machine_cpu.configure_compatibility()
    assert not machine_cpu.thumb_bx_pc_hooks
    assert handle not in machine_cpu.uc._callbacks
    assert machine_cpu.snapshot() == pristine


def test_generic_cpu_never_assumes_a_phone_instruction_exception():
    machine_cpu = cpu(halfword_policy="bytewise-scoped", halfword_sites=[0x1000],
        halfword_ram_ranges=[(0x2000, 0x1000)])
    machine_cpu.uc.mem_map(0x1000, 0x2000)
    machine_cpu.uc.mem_write(0x1000, (0xE1D010B0).to_bytes(4, "little"))
    machine_cpu.set_reg(0, 0x2001)
    machine_cpu.branch(0x1000)
    with pytest.raises(Trap, match="no instruction policy"):
        machine_cpu.run(1)


def test_shared_native_hook_import_preserves_legacy_monkeypatch_identity():
    from phoneemu import native_hooks
    from w5200 import native_hooks as legacy
    assert native_hooks is legacy
