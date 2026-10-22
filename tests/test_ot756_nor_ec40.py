"""Original EC40 caller fragments with synthetic request owners, not boot HLE."""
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
from test_ot756_nor_byte_tail import architecture, S as SEED_SP, STACK_BASE, SAVED_LR
from test_ot756_nor_packed_write import protected as common_protected, HANDLE, NODE, ALLOCATION
from test_ot756_ft17_lanes import seed_ft17, unlock_original
from test_ot756_flash_execute import until


PREFIX, UPPER, LOW = 0x3C54A, 0x3C57A, 0x3C580
S = 0x0314DD38  # Actual032 placement; all1C8bytes fit the native100A stack.
# Independent original BL-return/source/count table from EC40's instructions.
CASES = {
    0x03B6ED0B: ('ec40-marker-ed0b', 0x8E, 1, 0x7F),
    0x03B6ED49: ('ec40-header-ed49', 0x88, 8, None),
    0x03B6ED65: ('ec40-marker-ed65', 0x8E, 1, 0xFE),
    0x03B6EDD5: ('ec40-payload-edd5', None, None, None),
    0x03B6EE21: ('ec40-marker-ee21', 0x8E, 1, 0x3F),
    0x03B6EE5D: ('ec40-zero-ee5d', 0x7C, 4, 0),
    0x03B6EE83: ('ec40-marker-ee83', 0x8E, 1, 3),
    0x03B6EE9B: ('ec40-marker-ee9b', 0x8E, 1, 0x1F),
    0x03B6EEF3: ('ec40-marker-eef3', 0x8E, 1, 3),
}


def seed_ec40(machine, *, caller=0x03B6ED0B, parity=0, consumed=0, pc=None,
              queue_count=3):
    """Explicit native-shaped pool/Q/frame prerequisites, no allocation claim."""
    fixture = seed_ft17(machine, count=queue_count)
    # Reuse only the selected-code/allocator prerequisites and inert stack
    # bytes. Every consumed EC40 pointer/argument below uses actual032's SP.
    machine.write(S, machine.read(SEED_SP, 0x1C8))
    family, offset, count, fixed = CASES[caller]
    source = fixture['initial'] if offset is None else S + offset
    count = queue_count if count is None else count
    operation = 8 if caller == 0x03B6EE5D else 2
    mode, units, identifier, flags, request_offset = (8 if operation == 8 else 0), 2, 0x2B, 0, 0
    machine.write(fixture['queue'] + 0xC, bytes((operation, flags)))
    machine.write(S + 0x88, b'\x2B\x00\x02\x00\x9E\x0B\x7F\x08')
    machine.write(S + 0x7C, bytes(4))
    if fixed is not None: machine.write(source, bytes((fixed,)))
    target = 0x02E202BE + parity
    remaining, current = count-consumed, source+consumed
    pc = (PREFIX if parity and consumed == 0 else UPPER) if pc is None else pc
    parent_r7 = units if caller == 0x03B6ED0B else S + 0xA0
    words = {0x0C: 0xFFFFFFFF if pc == PREFIX else consumed,
        0x1C: target, 0x24: current, 0x28: remaining, 0x30: target, 0x38: source,
        0x4C: S + 0x8E, 0x50: parent_r7, 0x60: parent_r7, 0x64: caller,
        0xB4: fixture['initial'], 0xB8: S + 0xF8, 0xC8: flags, 0xCC: identifier,
        0xD4: 0x03B6FDA1, 0xD8: request_offset, 0xDC: identifier, 0xE0: queue_count,
        0xE4: units, 0xEC: flags, 0xF0: mode, 0x164: fixture['initial'],
        0x168: request_offset, 0x16C: identifier, 0x170: queue_count,
        0x184: 0x03B7F3D7, 0x188: flags, 0x18C: mode, 0x1A4: 0x03B6F121,
        0x1A8: flags, 0x1AC: operation, 0x1C0: fixture['queue'], 0x1C4: fixture['initial']}
    for relative, value in words.items(): machine.w32(S + relative, value)
    machine.write(S + 0x162, b'\x08')
    machine.write(S + 0x1BC, queue_count.to_bytes(2, 'little'))
    byte = machine.read(current, 1)[0]
    upper = machine.read(current + 1, 1)[0] if remaining > 1 else None
    r0 = (byte << 8 if pc == PREFIX else current + 1 if pc == UPPER else
          upper << 24 if remaining > 1 else 0xA5000000)
    for register, value in ((0, r0), (1, current - 0x1F if pc == PREFIX else current if pc == LOW else 0),
            (2, 0), (3, 1), (4, 0xFFFF), (5, target - 1 if pc == PREFIX else target+consumed),
            (6, 1), (7, 0), (10, STACK_BASE), (13, S),
            (14, SAVED_LR if consumed == 0 else 0x3C7E9)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(pc | 1); machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    fixture.update(family=family, caller=caller, source=source, call_count=count,
        current=current, remaining=remaining, pc=pc, target=target, parity=parity,
        fixed=fixed, operation=operation, mode=mode, units=units)
    return fixture


def protected(machine, fixture):
    values = list(common_protected(machine, fixture))
    values[1] = machine.read(S, 0x1C8)
    return tuple(values)


@pytest.mark.parametrize('caller', tuple(CASES))
@pytest.mark.parametrize('parity', (0, 1))
def test_ec40_sparse_source_extents_and_distinct_backing_counts(controlled_library, monkeypatch, caller, parity):
    machine = controlled_library
    fixture = seed_ec40(machine, caller=caller, parity=parity)
    before, read = protected(machine, fixture), machine.read
    allowed = {fixture['source']}
    if not parity and fixture['call_count'] > 1: allowed.add(fixture['source'] + 1)
    def bounded_read(address, size):
        for first, last in ((S+0x7B, S+0x81), (S+0x87, S+0x91),
                            (fixture['initial']-1, fixture['initial']+fixture['count']+1)):
            if address < last and first < address+size:
                assert size == 1 and address in allowed
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        packet = machine.nor_byte_tail.prepare(fixture['pc'], 2)
        assert architecture(machine) == before[0] and machine.nor_byte_tail.calls == 0
        machine.nor_byte_tail.apply(packet)
    register = 1 if parity else 0
    result = 0 if parity or fixture['call_count'] == 1 else read(fixture['source']+1, 1)[0]
    expected = deepcopy(before[0]); expected['shared'][register] = result; expected['pc'] = fixture['pc']+2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8]
    record = machine.nor_byte_tail.history[-1]
    assert record['family'] == 'writer-abi'
    assert record['remaining'] == fixture['call_count']
    assert record['buffer'] == fixture['source']
    assert record['original_target'] == fixture['target'] and record['program_mode'] == 1
    machine.nor_byte_tail.validate_state()


@pytest.mark.parametrize('caller', (0x03B6ED49, 0x03B6EDD5, 0x03B6EE5D))
def test_ec40_later_low_lane_uses_only_actual_consumed_byte(controlled_library, caller):
    machine = controlled_library
    fixture = seed_ec40(machine, caller=caller, parity=1, consumed=1, pc=LOW)
    before, byte = architecture(machine), machine.read(fixture['current'], 1)[0]
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(LOW, 2))
    expected = deepcopy(before); expected['shared'][1] = byte; expected['pc'] = LOW+2
    assert architecture(machine) == expected
    assert machine.nor_byte_tail.history[-1]['result'] == byte


def enter_parent(machine, fixture, start, *, first=False):
    for register, value in ((0, 0), (4, 0), (5, 0), (6, S+0x8E),
            (7, fixture['units'] if first else S+0xA0), (13, S+0x68)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(start | 1)


def test_original_ec40_initial_marker_header_and_fe_sequence(controlled_library):
    """Manual post-allocation EC40 fragment; original source construction runs."""
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_ec40(machine)
    start, relative, offset = 0x02E202B8, 0x620000, 0x2B8
    machine.w32(S+0x90, relative); machine.write(S+0xA6, offset.to_bytes(2, 'little'))
    machine.write(S+0x88, b'\xA5\xA5\xA5\xA5\x9E\x0B\xA5\xC9')
    # Type byte used by the header constructor is a native helper output,
    # separately supplied here; none of its construction is claimed.
    machine.w32(S+0xB8, S+0xF8); machine.write(S+0xF8, b'\x02')
    before = machine.flash._array(start-1, 10)
    enter_parent(machine, fixture, 0x03B6ECEE, first=True)
    until(machine, 0x03B6ED0A, budget=1000, quantum=20)
    assert machine.read(S+0x8E, 2) == b'\x7F\xC9'
    assert machine.flash.completed_operations == 1 and machine.cpu.reg(0) == 0
    until(machine, 0x03B6ED48, budget=2000, quantum=20)
    # Identifier2B, units2, old-used0B9E+2, stage7F, flags0<<4 | format8.
    header = b'\x2B\x00\x02\x00\xA0\x0B\x7F\x08'
    assert machine.read(S+0x88, 8) == header
    expected = bytearray(before)
    for index, byte in enumerate(header): expected[index+1] &= byte
    assert machine.flash._array(start-1, 10) == bytes(expected)
    assert machine.flash.completed_operations == 5 and machine.cpu.reg(0) == 0
    until(machine, 0x03B6ED64, budget=1000, quantum=20)
    expected[7] &= 0xFE
    assert machine.read(S+0x8E, 1) == b'\xFE'
    assert machine.flash._array(start-1, 10) == bytes(expected)
    assert machine.flash.completed_operations == 6 and machine.flash.pending is None
    assert machine.cpu.reg(13) == S+0x68 and machine.cpu.reg(0) == 0
    assert machine.u32(HANDLE+0x10) == NODE and machine.read(HANDLE+0x1C, 2) == b'\x01\0'


@pytest.mark.parametrize('caller,start,stop', (
    (0x03B6EDD5, 0x03B6EDC4, 0x03B6EDD4),
    (0x03B6EE21, 0x03B6EE08, 0x03B6EE20),
    (0x03B6EE5D, 0x03B6EE42, 0x03B6EE5C),
    (0x03B6EE83, 0x03B6EE6A, 0x03B6EE82),
    (0x03B6EE9B, 0x03B6EE82, 0x03B6EE9A),
    (0x03B6EEF3, 0x03B6EEDA, 0x03B6EEF2),
))
@pytest.mark.parametrize('parity', (0, 1))
def test_original_remaining_ec40_callers_construct_sources_and_run_writer(
        controlled_library, caller, start, stop, parity):
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_ec40(machine, caller=caller, parity=parity)
    relative = fixture['target']-0x02800000
    machine.w32(S+0x90, relative-6-0x2B0); machine.write(S+0xA6, b'\xB0\x02')
    machine.w32(S+0x9C, 6+0x2B0); machine.w32(S+0xBC, relative-6-0x100)
    machine.write(S+0xE8, b'\x00\x01'); machine.w32(S+0xC0, relative)
    # Earlier geometry output: units2 * item-size20h =40h. This only
    # admits the first original loop iteration, not a completed clear loop.
    machine.write(S+0xA4, b'\x40\x00')
    # Whole-zero source is constructed by the actual STR atEE4A. Payload is
    # already native-request-owned and must not be replaced by a fixture mask.
    expected_data = fixture['data'] if caller == 0x03B6EDD5 else bytes((fixture['fixed'],))*fixture['call_count']
    if caller != 0x03B6EDD5: machine.write(fixture['source'], b'\xA5'*fixture['call_count'])
    before = machine.flash._array(fixture['target']-1, fixture['call_count']+2)
    enter_parent(machine, fixture, start)
    until(machine, stop, budget=2000, quantum=20)
    assert machine.read(fixture['source'], fixture['call_count']) == expected_data
    expected = bytearray(before)
    for index, byte in enumerate(expected_data): expected[index+1] &= byte
    assert machine.flash._array(fixture['target']-1, fixture['call_count']+2) == bytes(expected)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S+0x68
    assert machine.flash.completed_operations == (fixture['call_count']+parity+1)//2
    assert machine.flash.pending is None
    assert {row['family'] for row in machine.nor_byte_tail.history} == {'writer-abi'}


@pytest.mark.parametrize('changed', ('caller', 'decoded-bl', 'source', 'count', 'progress',
    'cached-format', 'parent-r6', 'queue-offset', 'queue-id', 'queue-flags', 'queue-operation',
    'queue-head', 'foreign-lease', 'zero-upper-byte', 'zero-operation'))
def test_ec40_outer_metadata_is_not_a_lane_permission_but_foreign_bus_lease_rejects(controlled_library, changed):
    machine = controlled_library
    fixture = seed_ec40(machine, caller=0x03B6EE5D if changed.startswith('zero-') else 0x03B6ED0B)
    if changed == 'caller': machine.w32(S+0x64, 0x03B6ED0D)
    elif changed == 'decoded-bl': machine.memory.write_code(0x03B6ED06, bytes(4))
    elif changed == 'source': machine.w32(S+0x38, S+0x8F)
    elif changed == 'count': machine.w32(S+0x28, 2)
    elif changed == 'progress': machine.w32(S+0x0C, 2)
    elif changed == 'cached-format': machine.write(S+0x162, b'\x0E')
    elif changed == 'parent-r6': machine.w32(S+0x4C, S+0x8F)
    elif changed == 'queue-offset': machine.w32(fixture['queue']+4, 1)
    elif changed == 'queue-id': machine.write(fixture['queue']+8, b'\x2C\0')
    elif changed == 'queue-flags': machine.write(fixture['queue']+0xD, b'\x01')
    elif changed == 'queue-operation': machine.write(fixture['queue']+0xC, b'\x08')
    elif changed == 'queue-head': machine.w32(HANDLE+0x10, 0)
    elif changed == 'zero-upper-byte': machine.write(fixture['source']+1, b'\x01')
    elif changed == 'zero-operation':
        machine.write(fixture['queue']+0xC, b'\x02')
        for relative, value in ((0x1AC, 2), (0xF0, 0), (0x18C, 0)):
            machine.w32(S+relative, value)
    else: machine.device_transaction = (machine.board, fixture['target'], fixture['target']+2)
    before = protected(machine, fixture)
    if changed == 'foreign-lease':
        with pytest.raises(Trap): machine.nor_byte_tail.prepare(fixture['pc'], 2)
    else:
        assert machine.nor_byte_tail.prepare(fixture['pc'], 2) is not None
    assert protected(machine, fixture) == before


@pytest.mark.parametrize('changed', ('source-byte', 'source-lifetime', 'typed-count'))
def test_ec40_packet_revalidates_consumed_byte_without_reopening_caller_allocation(controlled_library, changed):
    machine = controlled_library
    fixture = seed_ec40(machine, caller=0x03B6ED49)
    packet = machine.nor_byte_tail.prepare(UPPER, 2)
    if changed == 'source-byte': machine.write(fixture['source']+1, b'\xE7')
    elif changed == 'source-lifetime': machine.w32(NODE+4, ALLOCATION+4)
    else: packet['record']['remaining'] = 8.0
    before = protected(machine, fixture)
    if changed == 'source-lifetime':
        assert machine.nor_byte_tail.prepare(UPPER, 2) == packet
    else:
        with pytest.raises(Trap): machine.nor_byte_tail.apply(packet)
    assert protected(machine, fixture) == before


@pytest.mark.parametrize('caller,field,value', (
    (0x03B6ED49, 'family', 'ec40-unknown'),
    (0x03B6ED49, 'remaining', True),
    (0x03B6ED49, 'buffer', S+0x89),
    (0x03B6EE5D, 'result', 1),
))
def test_ec40_retired_history_rejects_forged_typed_writer_relationships(controlled_library, caller, field, value):
    machine = controlled_library
    seed_ec40(machine, caller=caller)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    record = dict(machine.nor_byte_tail.history[-1]); record[field] = value
    machine.nor_byte_tail.history = deque((record,), maxlen=32)
    before = deepcopy(machine.nor_byte_tail.summary())
    with pytest.raises(ValueError): machine.nor_byte_tail.validate_state()
    assert machine.nor_byte_tail.summary() == before


def test_ec40_retired_state_never_reopens_old_stack_or_pool_lease(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    seed_ec40(machine, caller=0x03B6ED49)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    path = tmp_path/'ec40.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert clone.nor_byte_tail.firmware is None
    clone.write(S, bytes(0x1C8)); clone.w32(0x2D30, 0)
    clone.write(ALLOCATION-4, bytes(4)); clone.write(NODE-4, bytes(4))
    def forbidden(*args): pytest.fail('retired EC40 lease reopened expired guest metadata')
    with monkeypatch.context() as patch:
        patch.setattr(clone, 'read', forbidden); clone.nor_byte_tail.validate_state()
    retired = tmp_path/'retired.ppst'; save_state(clone, retired)
    assert load_state(clone, retired).nor_byte_tail.summary() == clone.nor_byte_tail.summary()


def test_v5_archive_policy_rejects_before_machine_construction(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_ec40(machine)
    path = tmp_path/'v5.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(lanes, 'POLICY', 'ot756-owned-ft17-byte-lanes-relocation-v5')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('v5 archive reached replacement machine construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine, fixture)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before
