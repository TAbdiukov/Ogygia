"""Passive halfword setup never starts AFE hardware or invents status/identity."""
import os
import struct

import pytest

from ot208.afe_config import AFEConfiguration, COEFFICIENTS, WRITES, ZERO_RESETS
from phoneemu.errors import Trap
from ot208 import afe_config as afe
import hashlib


def test_exact_native_initialization_and_documented_zero_read_modify_writes():
    backing = {}
    model = AFEConfiguration(backing)
    for address in ZERO_RESETS:
        assert model.read_override(address, 2) == 0
    writes = ((0x80400000, 0), (0x80500110, 0), (0x8050010C, 0),
              (0x80500100, 0x777), (0x80500108, 0x84), (0x80400020, 0),
              (0x80400024, 0), (0x80500208, 0), (0x80500204, 0x1120),
              (0x80500200, 0x77), (0x80400014, 0))
    for address, value in writes:
        assert model.write_override(address, 2, value)
        assert model.read_override(address, 2) == value
    assert model.write_override(0x80400018, 2, model.read_override(0x80400018, 2) & 0xFF08)
    assert model.write_override(0x80500104, 2, 0x40)
    assert model.write_override(0x8040000C, 2, 0x80)
    assert model.write_override(0x80400024, 2, model.read_override(0x80400024, 2) | 0x100)
    assert model.write_override(0x8040000C, 2, model.read_override(0x8040000C, 2) | 1)
    assert backing[0x80400024] == 0x100 and backing[0x8040000C] == 0x81
    assert backing[0x80400000] == backing[0x80400020] == 0


def test_equalizer_exactly45_native_halfword_writes_never_become_readable_ram():
    model = AFEConfiguration({})
    assert sorted(COEFFICIENTS) == list(range(0x80400040, 0x804000F4, 4))
    assert len(COEFFICIENTS) == 45
    for index, address in enumerate(sorted(COEFFICIENTS)):
        assert model.write_override(address, 2, 0x7FFF if index == 0 else 0)
        with pytest.raises(Trap, match='write-only'):
            model.read_override(address, 2)
    assert model.snapshot()['coefficient_registers'] == 45


@pytest.mark.parametrize('address', [0x80400000, 0x80400014, 0x80400018, 0x80400020,
                                    0x8050010C, 0x80500110, 0x80500208])
def test_unmodeled_enable_power_interface_loopback_or_agc_requests_remain_strict(address):
    model = AFEConfiguration({})
    for value in (1, 2, 0x8000, 0xFFFF):
        with pytest.raises(Trap, match='operation/configuration'):
            model.write_override(address, 2, value)
    assert model.read_override(address, 2) == 0


def test_nonzero_analog_reset_is_not_replaced_by_zero_and_revision_remains_unowned():
    backing = {}
    model = AFEConfiguration(backing)
    assert 0x80500108 not in backing
    with pytest.raises(Trap, match='no established reset/native value'):
        model.read_override(0x80500108, 2)
    model.write_override(0x80500108, 2, 0x84)
    assert model.read_override(0x80500108, 2) == 0x84
    assert model.read_override(0x80500004, 2) is None
    assert not model.write_override(0x80500004, 2, 0x8C01)
    model.write_override(0x80500104, 2, 0x4F)
    assert model.read_override(0x80500104, 2) == 0x4F


@pytest.mark.parametrize('width', [1, 4, True])
def test_all_owned_accesses_preserve_exact_halfword_width(width):
    model = AFEConfiguration({})
    for address in WRITES:
        with pytest.raises(Trap, match='width'):
            model.read_override(address, width)
        with pytest.raises(Trap, match='width'):
            model.write_override(address, width, WRITES[address][0])


@pytest.mark.parametrize('address', [0x80400004, 0x80400010, 0x80400028, 0x80400030,
    0x80400044 + 2, 0x804000F4, 0x80500114, 0x8050020C, 0x80500400, 0x5800021E])
def test_unowned_neighbors_and_active_calibration_units_are_not_range_wide_shadows(address):
    model = AFEConfiguration({})
    assert model.read_override(address, 2) is None
    assert not model.write_override(address, 2, 0)


def test_existing_backing_state_is_retained_but_invalid_values_do_not_leak_out():
    backing = {0x8040000C: 0x80, 0x80500108: 0x84}
    model = AFEConfiguration(backing)
    assert model.read_override(0x8040000C, 2) == 0x80
    assert model.read_override(0x80500108, 2) == 0x84
    for value in (True, 0x10000, 0x1234):
        backing[0x8040000C] = value
        with pytest.raises(Trap, match='retained'):
            model.read_override(0x8040000C, 2)
    with pytest.raises(ValueError):
        AFEConfiguration(None)


def test_iir_bus_request_is_strict_by_default_and_not_a_physical_register_reply():
    default = AFEConfiguration({})
    with pytest.raises(Trap, match='operation/configuration'):
        default.write_override(0x80400018, 2, 8)
    backing = {}
    model = AFEConfiguration(backing, retain_iir_request=True)
    assert model.read_override(0x80400018, 2) == 0
    assert model.write_override(0x80400018, 2, 8)
    assert backing[0x80400018] == 8
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(0x80400018, 2)
    assert model.read_override(0x80400000, 2) == model.read_override(0x80400020, 2) == 0
    state = model.snapshot()['iir_request']
    assert state['requests'] == 1 and state['retained_bus_word'] == 8
    assert state['physical_bit3'].startswith('UNKNOWN')
    assert 'no audio/filter execution' in state['effects']
    assert model.write_override(0x80400018, 2, 0)
    assert model.read_override(0x80400018, 2) == 0
    assert model.snapshot()['iir_request']['native_zero_overwrites'] == 1


@pytest.mark.parametrize('operation', [0x80400000, 0x80400020])
@pytest.mark.parametrize('value', [1, 8, None, True])
def test_request_cannot_execute_with_active_unknown_or_illtyped_operation_control(operation, value):
    backing = {}
    model = AFEConfiguration(backing, retain_iir_request=True)
    backing[operation] = value
    with pytest.raises(Trap, match='both known operation controls off'):
        model.write_override(0x80400018, 2, 8)
    assert backing[0x80400018] == 0 and model.iir_request_count == 0


@pytest.mark.parametrize('value', [1, 2, 4, 9, 0xFFFF, True, 8.0, None])
def test_optional_request_does_not_enable_other_loopbacks_reserved_bits_or_unknown_data(value):
    model = AFEConfiguration({}, retain_iir_request=True)
    with pytest.raises(Trap, match='operation/configuration'):
        model.write_override(0x80400018, 2, value)
    assert model.read_override(0x80400018, 2) == 0 and model.iir_request_count == 0


@pytest.mark.parametrize('width', [1, 4, True, 2.0])
def test_optional_iir_request_still_requires_the_exact_halfword_bus_width(width):
    model = AFEConfiguration({}, retain_iir_request=True)
    with pytest.raises(Trap, match='width'):
        model.write_override(0x80400018, width, 8)
    assert model.iir_request_count == 0


def test_iir_retention_option_is_boolean_and_existing_bus8_is_never_unknown_zero_readback():
    with pytest.raises(ValueError, match='boolean'):
        AFEConfiguration({}, retain_iir_request=1)
    backing = {0x80400018: 8}
    model = AFEConfiguration(backing, retain_iir_request=True)
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(0x80400018, 2)
    assert backing[0x80400018] == 8 and model.iir_request_count == 0


def test_opaque_vlb_masked_echo_retains_unknown_bit3_until_real_full_native_zero_overwrite():
    backing = {}
    model = AFEConfiguration(backing, retain_iir_request=True)
    assert model.word_known_mask(0x80400018) == 0xFFFF
    model.write_override(0x80400018, 2, 8)
    assert model.word_known_mask(0x80400018) == 0xFFF7
    model.record_vlb_masked_clear(value=0, pc=0x080D8D4E)
    assert backing[0x80400018] == 0 and model.word_known_mask(0x80400018) == 0xFFF7
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(0x80400018, 2)
    state = model.snapshot()['iir_request']
    assert state['current_bus_word'] == 0 and state['unknown_mask'] == 8
    assert state['known_mask'] == 0xFFF7 and state['opaque_masked_clears'] == 1
    assert state['native_zero_overwrites'] == 0
    with pytest.raises(Trap, match='partial echo provenance'):
        model.record_vlb_masked_clear(value=0, pc=0x080D8D4E)
    assert model.write_override(0x80400018, 2, 0)
    assert model.word_known_mask(0x80400018) == 0xFFFF
    assert model.read_override(0x80400018, 2) == 0
    assert model.snapshot()['iir_request']['native_zero_overwrites'] == 1


@pytest.mark.parametrize('changes', [dict(value=8), dict(value=True), dict(value=0.0),
    dict(pc=0x080D8D50), dict(pc=True), dict(pc=float(0x080D8D4E))])
def test_partial_vlb_record_rejects_nonexact_value_or_native_pc_without_mutation(changes):
    model = AFEConfiguration({}, retain_iir_request=True)
    model.write_override(0x80400018, 2, 8)
    with pytest.raises(Trap, match='partial echo provenance'):
        model.record_vlb_masked_clear(**(dict(value=0, pc=0x080D8D4E) | changes))
    assert model.backing[0x80400018] == 8 and model.vlb_masked_clears == 0


@pytest.mark.parametrize('enabled,initial', [(False, 0), (True, 0), (True, 8.0), (True, True)])
def test_partial_vlb_record_requires_an_exact_known_retained_request(enabled, initial):
    model = AFEConfiguration({0x80400018: initial}, retain_iir_request=enabled)
    with pytest.raises(Trap, match='partial echo provenance'):
        model.record_vlb_masked_clear()
    assert model.backing[0x80400018] == initial and model.vlb_masked_clears == 0
    assert model.word_known_mask(0x80400040) == 0


def test_existing_request_latch_upgrade_and_repeat_initialization_preserve_partial_knowledge():
    model = AFEConfiguration({0x80400018: 8}, retain_iir_request=True)
    for name in ('_vlb_unknown_mask', 'vlb_masked_clears', '_vlb_partial_recorded'):
        delattr(model, name)
    model.initialize_vlb_knowledge()
    assert model.word_known_mask(0x80400018) == 0xFFF7
    model.record_vlb_masked_clear()
    model.initialize_vlb_knowledge()
    assert model.word_known_mask(0x80400018) == 0xFFF7 and model.vlb_masked_clears == 1


def test_external_native_iir_request_tail_returns_without_any_filter_or_audio_response():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x80400000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40001000, struct.pack('<4I', 0, 0, 0, 0x08000001))
    model, reads, writes = AFEConfiguration({}, retain_iir_request=True), [], []
    def read(cpu, kind, address, width, value, user):
        reads.append((cpu.reg_read(UC_ARM_REG_PC), address, width))
        known = model.read_override(address, width)
        assert known is not None
        cpu.mem_write(address, known.to_bytes(width, 'little'))
    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        assert model.write_override(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80400000, end=0x80400FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80400000, end=0x80400FFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40001000)
    cpu.emu_start(0x08185529, 0x08000000, count=20)
    assert reads == [(0x0818552A, 0x80400018, 2)]
    assert writes == [(0x08185530, 0x80400018, 2, 8)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x08000000
    assert model.read_override(0x80400000, 2) == model.read_override(0x80400020, 2) == 0
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(0x80400018, 2)


@pytest.fixture
def coefficient_guard(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(afe, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x100C, afe.EQ_SAVED_RETURN)
    model = AFEConfiguration({})
    for address in COEFFICIENTS:
        model.write_override(address, 2, WRITES[address][0])
    regs, reads = {0: 0, 5: 0x80400040}, []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('discard guard attempted unbounded/device access')
    args = dict(memory_read=read, afe_snapshot=model.snapshot, registers=regs.__getitem__)
    guard = afe.OpaqueAFECoefficientRead(image, enabled=True, **args)
    return dict(guard=guard, image=image, sram=sram, model=model, regs=regs, reads=reads, args=args)


def issue_coefficient(fixture, **changes):
    args = dict(address=0x80400040 + 4 * fixture['regs'][0], width=2,
                pc=afe.EQ_READ_PC, sp=0x40001000, r2=0)
    args.update(changes)
    return fixture['guard'].read_override(**args)


def discard_coefficient(fixture, **changes):
    guard = fixture['guard']
    index = fixture['regs'][0]
    for pc in guard._steps:
        args = dict(r0=index + 1, r1=4 * (index + 1), r2=0, cpsr=0x33, sp=0x40001000)
        if index == 44:
            args.update(r0=1, r1=0x80000300, cpsr=0x20000033)
        if pc == guard._steps[-1]:
            args.update(changes)
        guard.observe_instruction(pc, **args)


def test_all45_discarded_coefficient_reads_remain_distinct_from_physical_readback(coefficient_guard):
    f, guard = coefficient_guard, coefficient_guard['guard']
    for index in range(45):
        f['regs'][0] = index
        assert issue_coefficient(f) == 0 and guard.sequence_pending
        assert not guard.write_override(0x80400040 + 4 * index, 2, 0, pc=afe.EQ_READ_PC)
        discard_coefficient(f)
        assert not guard.sequence_pending and guard.discarded_reads == index + 1
        with pytest.raises(Trap, match='write-only'):
            f['model'].read_override(0x80400040 + 4 * index, 2)
    assert issue_coefficient(f) is None
    state = guard.snapshot()
    assert state['reads'] == state['discarded_reads'] == state['expected_reads'] == 45
    assert state['physical_coefficient_readback'].startswith('UNKNOWN')


def test_discard_guard_default_and_unowned_reads_do_not_consult_runtime_state(coefficient_guard):
    f = coefficient_guard
    def unexpected(*args):
        raise AssertionError('unowned/disabled guard consulted runtime state')
    args = dict(memory_read=unexpected, afe_snapshot=unexpected, registers=unexpected)
    guard = afe.OpaqueAFECoefficientRead(f['image'], **args)
    assert guard.read_override(0x80400040, 2, pc=afe.EQ_READ_PC, sp=0x40001000) is None
    guard.enabled = True
    assert guard.read_override(0x80400018, 2, pc=afe.EQ_READ_PC, sp=0x40001000) is None


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(pc=afe.EQ_READ_PC + 2), dict(sp=0x1000), dict(sp=0x40001002), dict(address=0x80400044)])
def test_discard_guard_rejects_other_bus_width_pc_frame_or_index(coefficient_guard, changes):
    with pytest.raises(Trap):
        issue_coefficient(coefficient_guard, **changes)
    assert coefficient_guard['guard'].reads == 0


@pytest.mark.parametrize('register,value', [(0, 1), (0, True), (5, 0x80400044), (5, 0)])
def test_discard_guard_requires_native_index_and_base(coefficient_guard, register, value):
    coefficient_guard['regs'][register] = value
    with pytest.raises(Trap, match='index/base/order'):
        issue_coefficient(coefficient_guard, address=0x80400040)


@pytest.mark.parametrize('kind', ['coefficient', 'caller', 'helper', 'clobber', 'saved_return'])
def test_missing_requests_or_changed_code_and_caller_cannot_admit_unknown_reads(coefficient_guard, kind):
    f = coefficient_guard
    if kind == 'coefficient':
        f['model'].backing.pop(0x80400044)
    elif kind == 'saved_return':
        f['sram'][0x100C] ^= 2
    else:
        offset = {'caller': afe.EQ_CALLER[0], 'helper': afe.EQ_RESET_HELPER[0], 'clobber': 0x080D9054}[kind]
        f['image'][offset - 0x08000000] ^= 1
    with pytest.raises(Trap):
        issue_coefficient(f)


def test_discard_guard_rejects_nested_reads_writes_or_divergence_before_clobber(coefficient_guard):
    f, guard = coefficient_guard, coefficient_guard['guard']
    assert issue_coefficient(f) == 0
    with pytest.raises(Trap, match='previous opaque register'):
        issue_coefficient(f)
    with pytest.raises(Trap, match='guest write'):
        guard.observe_guest_write(0x40002000, 2, 0, pc=0x080DA5D8)
    with pytest.raises(Trap, match='diverged'):
        guard.observe_instruction(0x18, sp=0x40001000)
    assert guard.sequence_pending and guard.discarded_reads == 0


@pytest.mark.parametrize('changes', [dict(r0=0), dict(r1=0), dict(cpsr=0x20000033), dict(sp=0x40001004)])
def test_exact_known_clobber_is_required_before_releasing_opaque_value(coefficient_guard, changes):
    assert issue_coefficient(coefficient_guard) == 0
    with pytest.raises(Trap):
        discard_coefficient(coefficient_guard, **changes)
    assert coefficient_guard['guard'].sequence_pending


def test_final_coefficient_clobber_requires_callee_literal_and_preserved_native_carry(coefficient_guard):
    f = coefficient_guard
    for index in range(44):
        f['regs'][0] = index
        assert issue_coefficient(f) == 0
        discard_coefficient(f)
    f['regs'][0] = 44
    assert issue_coefficient(f) == 0
    with pytest.raises(Trap, match='clobber'):
        discard_coefficient(f, cpsr=0x33)
    assert f['guard'].sequence_pending and f['guard'].discarded_reads == 44


def test_discard_guard_rejects_wrong_image_or_constructor_inputs(coefficient_guard):
    f = coefficient_guard
    for image in (b'bad', None):
        with pytest.raises(ValueError):
            afe.OpaqueAFECoefficientRead(image, **f['args'])
    for changes in (dict(enabled=1), dict(memory_read=None), dict(registers=None), dict(afe_snapshot=None)):
        with pytest.raises(ValueError):
            afe.OpaqueAFECoefficientRead(f['image'], **(f['args'] | changes))


def test_external_raw_coefficient_read_results_are_exhaustively_discarded_before_any_write():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R5, UC_ARM_REG_CPSR, UC_ARM_REG_PC
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, kind, address, width, value, user: writes.append((address, width, value)))
    for index, end, expected in ((0, 0x080DA5D4, (1, 4, 0)),
                                (44, 0x080D9058, (1, 0x80000300, 0x20000000))):
        for opaque in range(0x10000):
            cpu.reg_write(UC_ARM_REG_CPSR, 0xF0000033)
            cpu.reg_write(UC_ARM_REG_R0, index)
            cpu.reg_write(UC_ARM_REG_R1, opaque)
            cpu.reg_write(UC_ARM_REG_R5, 0x80400040)
            cpu.emu_start(0x080DA5D9, end, count=20)
            assert cpu.reg_read(UC_ARM_REG_PC) == end
            assert (cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1),
                    cpu.reg_read(UC_ARM_REG_CPSR) & 0xF0000000) == expected
    assert writes == []


def test_external_native45_read_loop_uses_only_guarded_discarded_results():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                                  UC_ARM_REG_R5, UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_SP)
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for start, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x80400000, 0x1000)):
        cpu.mem_map(start, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x4000100C, struct.pack('<I', afe.EQ_SAVED_RETURN))
    model = AFEConfiguration({})
    for address in COEFFICIENTS:
        model.write_override(address, 2, WRITES[address][0])
    register_ids = {0: UC_ARM_REG_R0, 5: UC_ARM_REG_R5}
    guard = afe.OpaqueAFECoefficientRead(image, memory_read=lambda address, size: bytes(cpu.mem_read(address, size)),
        afe_snapshot=model.snapshot, registers=lambda n: cpu.reg_read(register_ids[n]), enabled=True)
    accesses = []
    def read(cpu, kind, address, width, value, user):
        accesses.append((address, width))
        representative = guard.read_override(address, width, pc=cpu.reg_read(UC_ARM_REG_PC),
            sp=cpu.reg_read(UC_ARM_REG_SP), r2=cpu.reg_read(UC_ARM_REG_R2))
        assert representative == 0
        cpu.mem_write(address, representative.to_bytes(width, 'little'))
    def instruction(cpu, address, width, user):
        guard.observe_instruction(address, r0=cpu.reg_read(UC_ARM_REG_R0), r1=cpu.reg_read(UC_ARM_REG_R1),
            r2=cpu.reg_read(UC_ARM_REG_R2), cpsr=cpu.reg_read(UC_ARM_REG_CPSR), sp=cpu.reg_read(UC_ARM_REG_SP))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80400040, end=0x804000F1)
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, kind, address, width, value, user:
                 guard.observe_guest_write(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC)))
    cpu.reg_write(UC_ARM_REG_SP, 0x40001000)
    cpu.reg_write(UC_ARM_REG_R5, 0x80400040)
    cpu.emu_start(0x080DA5D1, 0x080D905A, count=1000)
    assert accesses == [(address, 2) for address in sorted(COEFFICIENTS)]
    assert guard.reads == guard.discarded_reads == 45 and not guard.sequence_pending
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x080D905A
