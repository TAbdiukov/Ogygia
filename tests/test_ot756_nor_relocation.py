"""Bounded DDCC byte effects with synthetic owners, not filesystem/boot HLE."""
from collections import deque
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as lanes
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_nor_byte_tail import architecture, S, STACK_BASE, SAVED_LR
from test_ot756_nor_packed_write import protected, HANDLE, NODE, ALLOCATION
from test_ot756_ft17_lanes import seed_ft17, unlock_original, QUEUED
from test_ot756_flash_execute import until


PREFIX, UPPER, LOW = 0x3C54A, 0x3C57A, 0x3C580
# Exact direct native BL sites. The source extent is independent of the
# filesystem's allocation/index calculations, which remain guest code.
CASES = {
    0x03B6E031: ('ddcc-marker-e031', 0xE2, 1, 0x7F),
    0x03B6E073: ('ddcc-header-e073', 0xDC, 8, None),
    0x03B6E08F: ('ddcc-marker-e08f', 0xE2, 1, 0xFE),
    0x03B6E0F1: ('ddcc-marker-e0f1', 0xC4, 1, 0x7F),
    0x03B6E12D: ('ddcc-payload-e12d', None, None, None),
    0x03B6E17B: ('ddcc-marker-e17b', 0xC4, 1, 0x1F),
    0x03B6E193: ('ddcc-marker-e193', 0xE2, 1, 0x3F),
    0x03B6E1D7: ('ddcc-marker-e1d7', 0xE2, 1, 0x03),
    0x03B6E219: ('ddcc-marker-e219', 0xE2, 1, 0x1F),
    0x03B6E277: ('ddcc-marker-e277', 0xE2, 1, 0x03),
}


def seed_relocation(machine, *, caller=0x03B6E031, parity=0, consumed=0, pc=None,
                    queue_count=8):
    """Synthetic live owners/source initialization; no native allocator claim."""
    fixture = seed_ft17(machine, family=QUEUED, count=queue_count, parity=0)
    family, offset, count, fixed = CASES[caller]
    source = fixture['initial'] if offset is None else S + offset
    count = queue_count if count is None else count
    header = b'\x2B\x00\x01\x00\x9E\x0B\x7F\x0E'
    machine.write(S + 0xDC, header)
    if fixed is not None: machine.write(source, bytes((fixed,)))
    target = 0x02E202B6 + parity
    remaining, current = count - consumed, source + consumed
    pc = (PREFIX if parity and consumed == 0 else UPPER) if pc is None else pc
    words = {0x0C: 0xFFFFFFFF if pc == PREFIX else consumed,
             0x1C: target, 0x24: current, 0x28: remaining, 0x30: target,
             0x38: source, 0x50: S + 0xE2, 0x60: S + 0xE2, 0x64: caller}
    for relative, value in words.items(): machine.w32(S + relative, value)
    byte = machine.read(current, 1)[0]
    upper = machine.read(current + 1, 1)[0] if remaining > 1 else None
    r0 = (byte << 8 if pc == PREFIX else current + 1 if pc == UPPER else
          upper << 24 if remaining > 1 else 0xA5000000)
    for register, value in ((0, r0), (1, current - 0x1F if pc == PREFIX else current if pc == LOW else 0),
                            (2, 0), (3, 1), (4, 0xFFFF),
                            (5, target - 1 if pc == PREFIX else target + consumed),
                            (6, 1), (7, 0), (10, STACK_BASE), (13, S),
                            (14, SAVED_LR if consumed == 0 else 0x3C7E9)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(pc | 1); machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    fixture.update(family=family, caller=caller, source=source, call_count=count,
                   current=current, remaining=remaining, pc=pc, target=target,
                   parity=parity, fixed=fixed)
    return fixture


@pytest.mark.parametrize('caller', tuple(CASES))
@pytest.mark.parametrize('parity', (0, 1))
def test_disjoint_original_callers_use_only_initialized_source_object_bytes(
        controlled_library, monkeypatch, caller, parity):
    machine = controlled_library
    fixture = seed_relocation(machine, caller=caller, parity=parity,
                              queue_count=3 if caller == 0x03B6E073 else 8)
    before, read = protected(machine, fixture), machine.read
    allowed = {fixture['source']}
    if not parity and fixture['call_count'] > 1: allowed.add(fixture['source'] + 1)
    def bounded_read(address, size):
        # These are local objects, not an invitation to snapshot stack gaps.
        for first, last in ((S + 0xC0, S + 0xC8), (S + 0xDB, S + 0xE5)):
            if address < last and first < address + size:
                assert size == 1 and address in allowed
        if address < fixture['initial'] + fixture['count'] + 2 and fixture['initial'] - 2 < address + size:
            assert size == 1 and address in allowed
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        prepared = machine.nor_byte_tail.prepare(fixture['pc'], 2)
        assert architecture(machine) == before[0] and machine.nor_byte_tail.calls == 0
        machine.nor_byte_tail.apply(prepared)
    register = 1 if parity else 0
    result = 0 if parity or fixture['call_count'] == 1 else read(fixture['source'] + 1, 1)[0]
    expected = deepcopy(before[0]); expected['shared'][register] = result; expected['pc'] = fixture['pc'] + 2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8]
    record = machine.nor_byte_tail.history[-1]
    assert record['family'] == 'writer-abi'
    assert record['buffer'] == fixture['source']
    assert record['remaining'] == fixture['call_count']
    assert record['original_target'] == fixture['target'] and record['program_mode'] == 1
    machine.nor_byte_tail.validate_state()


@pytest.mark.parametrize('caller', (0x03B6E073, 0x03B6E12D))
def test_later_consumed_low_lane_reads_actual_header_or_request_byte(controlled_library, caller):
    machine = controlled_library
    fixture = seed_relocation(machine, caller=caller, parity=1, consumed=1, pc=LOW)
    expected = machine.read(fixture['current'], 1)[0]
    before = architecture(machine)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(LOW, 2))
    after = deepcopy(before); after['shared'][1] = expected; after['pc'] = LOW + 2
    assert architecture(machine) == after
    assert machine.nor_byte_tail.history[-1]['result'] == expected


def enter_parent(machine, fixture, start, *, saved_r4=0):
    for register, value in ((0, 0), (4, saved_r4), (5, 1), (6, 0),
                            (7, S + 0xE2), (13, S + 0x68)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(start | 1)


def test_original_initial_header_and_following_marker_sequence_executes_native_programs(controlled_library):
    """Manual post-allocation DDCC fragment; original header initialization runs."""
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_relocation(machine)
    # Output values are explicit synthetic prerequisites of the unexecuted
    # allocation helper. Header contents below are changed by native code.
    machine.w32(S + 0xE4, 0x620000)
    machine.write(S + 0xFA, b'\xB0\x02')
    # Poison each field constructed by the following instructions. The
    # native allocation-helper outputs units1/old-used0B9E remain prerequisites.
    machine.write(S + 0xDC, b'\xA5\xA5')
    machine.write(S + 0xE2, b'\xA5\xC9')
    start = 0x02E202B0
    before = machine.flash._array(start - 1, 10)
    enter_parent(machine, fixture, 0x03B6E018)
    until(machine, 0x03B6E030, budget=1000, quantum=20)
    assert machine.cpu.reg(0) == 0 and machine.flash.completed_operations == 1
    assert machine.read(S + 0xE2, 2) == b'\x7F\xC9'
    until(machine, 0x03B6E072, budget=2000, quantum=20)
    header = machine.read(S + 0xDC, 8)
    # Expected independently from original prerequisites/constructor arithmetic:
    # identifier2B, units1, used0B9E+1, stage7F, flags(typeE | input0<<4).
    expected_header = b'\x2B\x00\x01\x00\x9F\x0B\x7F\x0E'
    assert header == expected_header
    expected = bytearray(before)
    for index, byte in enumerate(expected_header): expected[index + 1] &= byte
    # The initial7F marker at header+6 is already included in this AND.
    assert machine.flash._array(start - 1, 10) == bytes(expected)
    assert machine.flash.completed_operations == 5 and machine.cpu.reg(0) == 0
    until(machine, 0x03B6E08E, budget=1000, quantum=20)
    assert machine.read(S + 0xE2, 1) == b'\xFE'
    expected[7] &= 0xFE
    assert machine.flash._array(start - 1, 10) == bytes(expected)
    assert machine.flash.completed_operations == 6 and machine.flash.pending is None
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert {row['family'] for row in machine.nor_byte_tail.history} == {'writer-abi'}
    assert machine.u32(HANDLE + 0x10) == NODE and machine.read(HANDLE + 0x1C, 2) == b'\x01\0'


@pytest.mark.parametrize('caller,start,stop', (
    (0x03B6E0F1, 0x03B6E0DA, 0x03B6E0F0),
    (0x03B6E17B, 0x03B6E16A, 0x03B6E17A),
    (0x03B6E193, 0x03B6E17A, 0x03B6E192),
    (0x03B6E1D7, 0x03B6E1B2, 0x03B6E1D6),
    (0x03B6E219, 0x03B6E202, 0x03B6E218),
    (0x03B6E277, 0x03B6E25E, 0x03B6E276),
))
def test_original_remaining_marker_constructors_run_without_fs_allocation_replacement(
        controlled_library, caller, start, stop):
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_relocation(machine, caller=caller)
    relative = fixture['target'] - 0x02800000
    machine.w32(S + 0xD0, relative - 4 if caller == 0x03B6E0F1 else relative)
    machine.w32(S + 0xE4, relative - 6 - 0x2B0)
    machine.write(S + 0xFA, b'\xB0\x02')
    machine.w32(S + 0x118, relative - 6 - 0x100)
    machine.write(S + 0x140, b'\x00\x01')
    before = machine.flash._array(fixture['target'] - 1, 3)
    machine.write(fixture['source'], b'\xA5')
    enter_parent(machine, fixture, start, saved_r4=0x1F if caller == 0x03B6E219 else 0)
    until(machine, stop, budget=1000, quantum=20)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.read(fixture['source'], 1) == bytes((fixture['fixed'],))
    assert machine.flash._array(fixture['target'] - 1, 3) == bytes((
        before[0], before[1] & fixture['fixed'], before[2]))
    assert machine.flash.completed_operations == 1 and machine.nor_byte_tail.calls == 1
    assert machine.nor_byte_tail.history[-1]['family'] == 'writer-abi'


@pytest.mark.parametrize('parity', (0, 1))
def test_original_new_queued_payload_caller_executes_full_writer(controlled_library, parity):
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_relocation(machine, caller=0x03B6E12D, parity=parity, queue_count=3)
    machine.w32(S + 0xD0, fixture['target'] - 0x02800000)
    machine.w32(S + 0xC8, 0)
    before = machine.flash._array(fixture['target'] - 1, 5)
    enter_parent(machine, fixture, 0x03B6E11A)
    until(machine, 0x03B6E12C, budget=2000, quantum=20)
    expected = bytearray(before)
    for index, byte in enumerate(fixture['data']): expected[index + 1] &= byte
    assert machine.flash._array(fixture['target'] - 1, 5) == bytes(expected)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.flash.completed_operations == 2 and machine.nor_byte_tail.calls == 2
    assert {row['family'] for row in machine.nor_byte_tail.history} == {'writer-abi'}


@pytest.mark.parametrize('changed', ('caller', 'decoded-bl', 'source-pointer', 'call-count',
    'progress', 'marker-value', 'parent-r7', 'queue-offset', 'queue-head', 'foreign-lease'))
def test_outer_caller_metadata_is_not_a_lane_permission_but_foreign_bus_lease_rejects(controlled_library, changed):
    machine = controlled_library
    fixture = seed_relocation(machine)
    if changed == 'caller': machine.w32(S + 0x64, 0x03B6E031 + 2)
    elif changed == 'decoded-bl': machine.memory.write_code(0x03B6E02C, bytes(4))
    elif changed == 'source-pointer': machine.w32(S + 0x38, S + 0xE1)
    elif changed == 'call-count': machine.w32(S + 0x28, 2)
    elif changed == 'progress': machine.w32(S + 0x0C, 2)
    elif changed == 'marker-value': machine.write(S + 0xE2, b'\xFE')
    elif changed == 'parent-r7': machine.w32(S + 0x60, S + 0xE3)
    elif changed == 'queue-offset': machine.w32(fixture['queue'] + 4, 1)
    elif changed == 'queue-head': machine.w32(HANDLE + 0x10, 0)
    else: machine.device_transaction = (machine.board, fixture['target'], fixture['target'] + 2)
    before = protected(machine, fixture)
    if changed == 'foreign-lease':
        with pytest.raises(Trap): machine.nor_byte_tail.prepare(fixture['pc'], 2)
    else:
        # These fields belong to the caller. The actual writer's current
        # buffer/count and original instruction still define the load.
        assert machine.nor_byte_tail.prepare(fixture['pc'], 2) is not None
    assert protected(machine, fixture) == before


def test_old_family_parent_metadata_does_not_gate_the_understood_writer(controlled_library):
    machine = controlled_library
    fixture = seed_ft17(machine, count=3, parity=0)
    machine.w32(S + 0x60, S + 0xE2)
    before = protected(machine, fixture)
    assert machine.nor_byte_tail.prepare(UPPER, 2) is not None
    assert protected(machine, fixture) == before


@pytest.mark.parametrize('changed', ('source-byte', 'source-lifetime', 'typed-remaining'))
def test_prepare_rechecks_consumed_byte_and_typed_packet_without_reopening_caller_lease(controlled_library, changed):
    machine = controlled_library
    fixture = seed_relocation(machine, caller=0x03B6E073)
    prepared = machine.nor_byte_tail.prepare(UPPER, 2)
    if changed == 'source-byte': machine.write(fixture['source'] + 1, b'\xE7')
    elif changed == 'source-lifetime': machine.w32(NODE + 4, ALLOCATION + 4)
    else: prepared['record']['remaining'] = 8.0
    before = protected(machine, fixture)
    if changed == 'source-lifetime':
        assert machine.nor_byte_tail.prepare(UPPER, 2) == prepared
    else:
        with pytest.raises(Trap): machine.nor_byte_tail.apply(prepared)
    assert protected(machine, fixture) == before


@pytest.mark.parametrize('field,value', (('family', 'ddcc-unknown'), ('remaining', True),
                                       ('buffer', S + 0xDD)))
def test_retired_history_requires_typed_writer_abi_relationships(controlled_library, field, value):
    machine = controlled_library
    seed_relocation(machine, caller=0x03B6E073)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    record = dict(machine.nor_byte_tail.history[-1]); record[field] = value
    machine.nor_byte_tail.history = deque((record,), maxlen=32)
    before = deepcopy(machine.nor_byte_tail.summary())
    with pytest.raises(ValueError): machine.nor_byte_tail.validate_state()
    assert machine.nor_byte_tail.summary() == before


def test_new_retired_source_lease_is_not_reopened_by_state_restore(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    seed_relocation(machine, caller=0x03B6E073)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    path = tmp_path / 'relocation.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert clone.nor_byte_tail.firmware is None
    clone.write(S, bytes(0x224)); clone.w32(0x2D30, 0)
    clone.write(ALLOCATION - 4, bytes(4)); clone.write(NODE - 4, bytes(4))
    def forbidden(*args): pytest.fail('retired relocation lease reopened expired metadata')
    with monkeypatch.context() as patch:
        patch.setattr(clone, 'read', forbidden); clone.nor_byte_tail.validate_state()
    expired = tmp_path / 'expired.ppst'; save_state(clone, expired)
    assert load_state(clone, expired).nor_byte_tail.summary() == clone.nor_byte_tail.summary()


def test_v4_state_policy_rejects_before_replacement_construction(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_relocation(machine)
    path = tmp_path / 'v4.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(lanes, 'POLICY', 'ot756-owned-ft17-byte-lanes-v4'); save_state(machine, path)
    def forbidden(*args): pytest.fail('v4 state reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine, fixture)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before
