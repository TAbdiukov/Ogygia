"""Native masked Thumb loads in the external copied flash helper."""
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.packed_flash import BYTE_LOAD_SITES, CODE_START, CODE_END, RAW_DELTA, PackedFlashByteLoads
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


SOURCE, STACK = 0x03070020, 0x00100F80


@pytest.fixture
def packed(abi):
    abi.memory.map(MemoryRegion(0x41000, 0x1000, 'fixture original copied flash helper', 'rx'))
    abi.write(0x41000, abi.firmware.data[0x41000 + RAW_DELTA:0x42000 + RAW_DELTA])
    abi.packed_bytes = PackedFlashByteLoads(abi)
    abi.cpu.set_reg(13, STACK)
    abi.cpu.set_reg(6, 1)
    yield abi
    abi.packed_bytes.close()


def run_to(machine, entry, boundary):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original_byte_sequence_completed')
        uc.emu_stop()

    hook = machine._code_hook(reached, boundary)
    try:
        machine.cpu.branch(entry | 1)
        assert machine.run(2, quantum=100) == 'original_byte_sequence_completed'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('parity', [0, 1])
def test_external_original_even_destination_assembles_both_source_parities(packed, parity):
    source = SOURCE + parity
    packed.write(source, b'\x3a\xc7\xe5')
    packed.w32(STACK + 0x24, source)
    before = packed.read(0x03A00000, len(packed.firmware.data))
    run_to(packed, 0x41C94, 0x41CA8)
    assert packed.cpu.reg(0) == 0xC73A
    assert packed.packed_bytes.loads == 1
    assert packed.read(source, 3) == b'\x3a\xc7\xe5'
    assert packed.read(0x03A00000, len(before)) == before
    assert_virtual_nor_views(packed)


@pytest.mark.parametrize('parity', [0, 1])
def test_external_original_odd_destination_preserves_masked_low_byte(packed, parity):
    source = SOURCE + parity
    packed.write(source - 1, b'\x3a\xc7\xe5')
    packed.w32(STACK + 0x24, source)
    run_to(packed, 0x41C54, 0x41C6C)
    assert packed.cpu.reg(0) == 0xC7FF
    assert packed.packed_bytes.loads == 1


@pytest.mark.parametrize('site', BYTE_LOAD_SITES)
def test_external_exact_odd_load_changes_only_destination_and_pc(packed, site):
    destination, base, immediate, delta = BYTE_LOAD_SITES[site]
    source = SOURCE + (1 if delta == 0 else 0)
    operand = source + delta
    packed.write(operand, b'\x7a\xd3')
    for register in range(13):
        packed.cpu.set_reg(register, 0x12340000 + register)
    packed.cpu.set_reg(6, 1)
    packed.cpu.set_reg(base, operand - immediate)
    packed.w32(STACK + 0x24, source)
    packed.cpu.branch(site | 1)
    packed.uc.reg_write(UC_ARM_REG_CPSR, 0xB00000F3)
    expected = packed.cpu.snapshot()
    expected['registers'][destination] = 0x7A
    expected['registers'][15] = site + 2
    run_to(packed, site, site + 2)
    assert packed.cpu.snapshot() == expected
    assert packed.packed_bytes.loads == 1


@pytest.mark.parametrize('location', [0x41C98, 0x41C9C, 0x41CA6,
                                    0x03A00000 + 0x41C98 + RAW_DELTA])
def test_external_changed_load_mask_or_original_source_stops(packed, location):
    packed.w32(STACK + 0x24, SOURCE)
    packed.cpu.set_reg(0, SOURCE + 1)
    packed.write(location, bytes((packed.read(location, 1)[0] ^ 1,)))
    packed.cpu.branch(0x41C99)
    with pytest.raises(Trap, match='packed flash byte native code changed'):
        packed.run(1, quantum=100)
    assert packed.packed_bytes.loads == 0


@pytest.mark.parametrize('operand', [0x00100101, 0x06000001, 0x03A00101, 0x03200001])
def test_external_foreign_ram_mmio_and_nor_are_not_byte_extraction_operands(packed, operand):
    packed.w32(STACK + 0x24, operand - 1)
    packed.cpu.set_reg(0, operand)
    packed.cpu.branch(0x41C99)
    with pytest.raises(Trap, match='outside established RAM'):
        packed.run(1, quantum=100)
    assert packed.packed_bytes.loads == 0


@pytest.mark.parametrize('source_base', [0x220C, 0x03070020])
@pytest.mark.parametrize('parity', [0, 1])
@pytest.mark.parametrize('odd_destination', [False, True])
def test_external_native_byte_sequences_accept_both_established_ram_banks(
        packed, source_base, parity, odd_destination):
    if source_base < 0x60000:
        packed.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture internal RAM', 'rw', 0))
    stack = 0x2198 if source_base < 0x60000 else STACK
    packed.cpu.set_reg(13, stack)
    source = source_base + parity
    packed.write(source - 1, b'\x3a\xc7\xe5\x92')
    packed.w32(stack + 0x24, source)
    before = packed.read(source - 1, 4)
    if odd_destination:
        run_to(packed, 0x41C54, 0x41C6C)
        assert packed.cpu.reg(0) == 0xC7FF
    else:
        run_to(packed, 0x41C94, 0x41CA8)
        assert packed.cpu.reg(0) == 0xE5C7
    assert packed.packed_bytes.loads == 1
    assert packed.read(source - 1, 4) == before


@pytest.mark.parametrize('operand', [0x00000001, 0x00000FFF, 0x0005FFFF, 0x00060001])
def test_external_vector_page_and_internal_ram_boundaries_remain_unsupported(packed, operand):
    packed.w32(STACK + 0x24, operand - 1)
    packed.cpu.set_reg(0, operand)
    packed.cpu.branch(0x41C99)
    with pytest.raises(Trap, match='outside established RAM'):
        packed.run(1, quantum=100)
    assert packed.packed_bytes.loads == 0


@pytest.mark.parametrize('permissions', [None, 'r', 'rx', 'w'])
def test_external_internal_operand_requires_live_readable_writable_ram(packed, permissions):
    if permissions is not None:
        packed.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture nonwritable/nonreadable bank', permissions))
    packed.w32(STACK + 0x24, 0x220C)
    packed.cpu.set_reg(0, 0x220D)
    packed.cpu.branch(0x41C99)
    with pytest.raises(Trap, match='not ordinary writable RAM'):
        packed.run(1, quantum=100)
    assert packed.packed_bytes.loads == 0


@pytest.mark.parametrize('fault', ['mode', 'source'])
def test_external_changed_native_mode_or_stack_operand_stops(packed, fault):
    packed.w32(STACK + 0x24, SOURCE + (2 if fault == 'source' else 0))
    packed.cpu.set_reg(0, SOURCE + 1)
    if fault == 'mode':
        packed.cpu.set_reg(6, 2)
    packed.cpu.branch(0x41C99)
    with pytest.raises(Trap, match='packed flash byte'):
        packed.run(1, quantum=100)
    assert packed.packed_bytes.loads == 0


@pytest.mark.parametrize('source', [0x220C, SOURCE])
def test_external_exact_byte_read_honors_cpu_resource_reader_guards(packed, source):
    if source < 0x60000:
        packed.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture internal RAM', 'rw', 0))
    observed = []
    def denied(address, size):
        observed.append((address, size))
        raise Trap('fixture opaque source is unavailable')
    previous = packed.cpu.memory_read
    packed.cpu.memory_read = denied
    packed.w32(STACK + 0x24, source)
    packed.cpu.set_reg(0, source + 1)
    packed.cpu.branch(0x41C99)
    try:
        with pytest.raises(Trap, match='fixture opaque source'):
            packed.run(1, quantum=100)
    finally:
        packed.cpu.memory_read = previous
    assert observed == [(source + 1, 1)]
    assert packed.packed_bytes.loads == 0


def test_external_changed_image_cannot_authorize_packed_byte_policy(packed):
    packed.firmware = replace(packed.firmware, data=b'\xff' + packed.firmware.data[1:])
    with pytest.raises(Trap, match='exact supported firmware image'):
        PackedFlashByteLoads(packed)


def test_external_unregistered_odd_halfword_still_uses_strict_cpu_policy(packed):
    packed.write(0x00100200, bytes.fromhex('00887047'))
    with pytest.raises(Trap, match='unaligned halfword is UNPREDICTABLE'):
        packed.call(0x00100200, SOURCE + 1)


@pytest.mark.parametrize('enabled', [False, True])
def test_external_machine_installs_packed_byte_policy_only_with_compatibility(firmware, tmp_path, enabled):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=enabled))
    assert (machine.packed_flash_bytes is not None) is enabled
    assert machine.snapshot()['packed_flash_bytes']['enabled'] is enabled
