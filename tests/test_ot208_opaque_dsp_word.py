"""An opaque nonessential boot value cannot escape into later guest input."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_dsp_word as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1024, 0x0819800F)
    state = dict(firmware_sha256=opaque.UNLOCKED_SHA256, phase='complete', completed_control_exchange=True,
                 consumed_patch_records=44, post_ready_table_records=129, post_ready_table_applied=129,
                 post_ready_table_complete=True, post_ready_table_sha256=opaque.POST_TABLE_SHA256)
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('opaque guard attempted an unbounded/device read')
    guard = opaque.OpaqueDSPBootWord(image, memory_read=read, peer_snapshot=lambda: state, enabled=True)
    return dict(guard=guard, image=image, sram=sram, state=state, reads=reads, read=read)


def issue(guard, **changes):
    arguments = dict(address=opaque.SOURCE, width=2, pc=opaque.READ_PC,
                     sp=0x40001000, r4=opaque.UNKNOWN_START)
    arguments.update(changes)
    return guard.read_override(**arguments)


def discard(guard):
    assert issue(guard) == 0
    guard.observe_instruction(opaque.STORE_PC)
    guard.observe_guest_write(opaque.UNKNOWN_START, 2, 0, pc=opaque.STORE_PC)
    for pc in opaque.FOLLOWING_PCS[1:]:
        guard.observe_instruction(pc, r0=1, r1=1)


def test_default_disabled_never_resolves_the_unknown_source_or_arms_guards(context):
    guard = opaque.OpaqueDSPBootWord(context['image'], memory_read=context['read'],
                                    peer_snapshot=lambda: context['state'])
    assert issue(guard) is None
    assert not guard.sequence_pending and guard.unknown_byte_mask == 0
    guard.check_guest_read(opaque.UNKNOWN_START, 2)
    guard.check_guest_read(opaque.UNKNOWN_START, 0)
    guard.observe_guest_write(opaque.UNKNOWN_START, 0, 0, pc=0)
    guard.observe_instruction(0x1234)
    assert not guard.snapshot()['issued'] and not context['reads']


def test_guard_checks_native_context_and_does_not_claim_a_physical_word(context):
    guard = context['guard']
    assert guard.read_override(opaque.SOURCE + 2, 2, pc=opaque.READ_PC, sp=0, r4=0) is None
    discard(guard)
    state = guard.snapshot()
    assert state['discarded_register_verified'] and not guard.sequence_pending
    assert state['physical_dsp_word'] == 'UNKNOWN' and state['algorithm_outputs'] == 'unsupported'
    assert guard.unknown_range == (0xBB428, 0xBB42A) and guard.unknown_byte_mask == 3
    guard.check_functional_read(opaque.UNKNOWN_START, 0)
    assert not any(address == opaque.SOURCE for address, _ in context['reads'])
    with pytest.raises(Trap, match='single current native'):
        issue(guard)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(pc=opaque.READ_PC + 2),
                                    dict(r4=0xBB42A), dict(sp=0x50000000), dict(sp=0x40001002)])
def test_other_widths_callers_destinations_and_unbounded_stacks_remain_strict(context, changes):
    with pytest.raises(Trap):
        issue(context['guard'], **changes)
    assert not context['guard'].sequence_pending and context['guard'].unknown_byte_mask == 0


@pytest.mark.parametrize('key', ['firmware_sha256', 'phase', 'completed_control_exchange', 'consumed_patch_records',
                               'post_ready_table_records', 'post_ready_table_applied',
                               'post_ready_table_complete', 'post_ready_table_sha256'])
def test_every_completed_peer_and_table_condition_is_required(context, key):
    context['state'][key] = None
    with pytest.raises(Trap, match='complete native post-ready table'):
        issue(context['guard'])
    assert not context['guard'].snapshot()['issued']


@pytest.mark.parametrize('target', ['function', 'literal', 'caller', 'saved_return'])
def test_live_native_code_and_exact_current_l1_return_frame_are_guarded(context, target):
    if target == 'saved_return':
        context['sram'][0x1024] ^= 2
    else:
        context['image'][{'function': 0x1976A6, 'literal': 0x1976E8, 'caller': 0x198010}[target]] ^= 1
    with pytest.raises(Trap):
        issue(context['guard'])
    assert not context['guard'].snapshot()['issued']


@pytest.mark.parametrize('failure', ['irq', 'skip_store', 'different_write', 'wrong_store_width',
                                   'wrong_store_value', 'duplicate_store', 'changed_code', 'r0_not_discarded'])
def test_tail_divergence_or_any_unexpected_write_stops_before_register_can_escape(context, failure):
    guard = context['guard']
    issue(guard)
    with pytest.raises(Trap):
        if failure == 'irq':
            guard.observe_instruction(0x18)
        elif failure == 'skip_store':
            guard.observe_instruction(opaque.STORE_PC)
            guard.observe_instruction(0x081976AA)
        else:
            guard.observe_instruction(opaque.STORE_PC)
            if failure == 'different_write':
                guard.observe_guest_write(0x40001000, 4, 0, pc=opaque.STORE_PC)
            elif failure == 'wrong_store_width':
                guard.observe_guest_write(opaque.UNKNOWN_START, 1, 0, pc=opaque.STORE_PC)
            elif failure == 'wrong_store_value':
                guard.observe_guest_write(opaque.UNKNOWN_START, 2, 1, pc=opaque.STORE_PC)
            else:
                guard.observe_guest_write(opaque.UNKNOWN_START, 2, 0, pc=opaque.STORE_PC)
                if failure == 'duplicate_store':
                    guard.observe_guest_write(opaque.UNKNOWN_START, 2, 0, pc=opaque.STORE_PC)
                elif failure == 'changed_code':
                    context['image'][0x1976AA] ^= 1
                    guard.observe_instruction(0x081976AA)
                else:
                    for pc in opaque.FOLLOWING_PCS[1:]:
                        guard.observe_instruction(pc, r0=0, r1=1)
    assert guard.unknown_byte_mask == 3 and guard.sequence_pending


@pytest.mark.parametrize('method', ['check_guest_read', 'check_code_fetch', 'check_functional_read'])
@pytest.mark.parametrize('address,size', [(0xBB428, 1), (0xBB429, 1), (0xBB426, 4),
                                         (0xBB421, 8), (0xBB420, 16), (0xBB3E9, 64)])
def test_all_overlapping_reads_fetches_and_functional_copies_are_diagnostic(context, method, address, size):
    guard = context['guard']
    discard(guard)
    with pytest.raises(Trap, match='consume the unknown DSP word'):
        getattr(guard, method)(address, size)
    getattr(guard, method)(0xBB420, 8)
    getattr(guard, method)(0xBB42A, 8)


def test_known_overwrites_clear_only_the_bytes_actually_written(context):
    guard = context['guard']
    discard(guard)
    guard.observe_guest_write(0xBB427, 2, 0x1234, pc=0x100)
    assert guard.unknown_byte_mask == 2
    guard.check_guest_read(0xBB428, 1)
    with pytest.raises(Trap):
        guard.check_guest_read(0xBB428, 2)
    guard.observe_guest_write(0xBB429, 1, 0xA5, pc=0x102)
    assert guard.unknown_byte_mask == 0 and guard.snapshot()['known_overwrite_bytes'] == 2
    guard.check_guest_read(0xBB420, 16)


def test_an_overlapping_full_known_store_can_replace_both_unknown_bytes(context):
    guard = context['guard']
    discard(guard)
    guard.observe_guest_write(0xBB426, 4, 0x12345678, pc=0x100)
    assert guard.unknown_byte_mask == 0


def test_factory_requires_verified_image_and_typed_enable(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        opaque.OpaqueDSPBootWord(context['image'][:-1], memory_read=context['read'], peer_snapshot=lambda: {})
    with pytest.raises(ValueError, match='boolean'):
        opaque.OpaqueDSPBootWord(context['image'], memory_read=context['read'], peer_snapshot=lambda: {}, enabled=1)


def test_real_external_tail_discards_every_possible_unknown_halfword():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR,
    )
    image, _ = load_unlocked(path)
    assert hashlib.sha256(image.data[0x1976A4:0x1976AE]).hexdigest() == (
        '935843d414bfc48e1d7910f4c0c1605a46fb340f6c9a56507329ca24de60221c')
    assert hashlib.sha256(image.data[0x19800A:0x198012]).hexdigest() == (
        'bec9eb1abc8a1dfcb6c8e79a378ce083123e3aff93612bae56523473336b6232')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x40000000, 0xA000),
                          (0x08000000, 0x400000), (opaque.SOURCE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(0x40001014, struct.pack('<5I', 0x1111, 0x2222, 0x3333, 0x4444, 0x0819800F))
    registers = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                 UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                 UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                 UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR)
    for index, register in enumerate(registers[:13]):
        cpu.reg_write(register, 0x1000 + index)
    cpu.reg_write(UC_ARM_REG_LR, 0x0819800F)
    baseline = None
    for value in range(65536):
        cpu.reg_write(UC_ARM_REG_R4, opaque.UNKNOWN_START)
        cpu.reg_write(UC_ARM_REG_SP, 0x40001000)
        cpu.reg_write(UC_ARM_REG_CPSR, 0xA00000F3)
        cpu.mem_write(opaque.SOURCE, value.to_bytes(2, 'little'))
        cpu.emu_start(0x081976A5, 0x08198012, count=20)
        assert int.from_bytes(cpu.mem_read(opaque.UNKNOWN_START, 2), 'little') == value
        actual = tuple(cpu.reg_read(register) for register in registers)
        if baseline is None:
            baseline = actual
        assert actual == baseline
        assert cpu.reg_read(UC_ARM_REG_R0) == cpu.reg_read(UC_ARM_REG_R1) == 1
