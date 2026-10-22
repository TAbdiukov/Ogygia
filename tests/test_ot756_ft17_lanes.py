"""Original FT17 instructions with synthetic ownership, not a phone boot."""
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
from test_ot756_nor_byte_tail import architecture, seed as seed_tail, S, STACK_BASE, SAVED_LR
from test_ot756_nor_packed_write import seed_bulk, protected, ALLOCATION, HANDLE, NODE
from test_ot756_flash_execute import until


PREFIX, UPPER, LOW = 0x3C54A, 0x3C57A, 0x3C580
QUEUED, INITIAL, NEW, OLD, LEGACY = (
    'queued-payload', 'initial-marker', 'new-marker', 'old-marker-normal', 'legacy-count1-tail')
RETURNS = {QUEUED: 0x03B6DEFD, INITIAL: 0x03B6DEC3,
           NEW: 0x03B6DF55, OLD: 0x03B6DF81}
PREFIX_KIND, TAIL_KIND = 'odd-target-prefix-discard', 'count1-tail-discard'
LOW_KIND, UPPER_KIND = 'odd-buffer-payload-byte', 'consumed-upper-byte'


def seed_ft17(machine, *, family=QUEUED, count=10, parity=0, consumed=0,
              pc=None, new=1, old=0, nibbles=2, item=None, offset=0, data=None):
    """Explicit native-shaped metadata; no allocation/receive/parent execution claim."""
    if family != QUEUED:
        new, old, nibbles, item = 3, 2, 0x12, 1
        count = 1
    item = max(count + offset, 0x10) if item is None else item
    fixture = seed_bulk(machine, count=count, request_offset=offset, payload=data)
    initial = fixture['initial']
    selected = old if family == OLD else new
    if family == QUEUED:
        target = 0x02E30DC6 + parity
        base = target - 0x02800000 - (nibbles + 1) // 2 - new * item - offset
        original_source, source_count = initial, count
    else:
        base = 0x2A989C + (parity ^ 1)
        target = 0x02800000 + base + selected // 2
        original_source, source_count = S + 0xC4, 1
    pc = (PREFIX if parity and consumed == 0 else UPPER) if pc is None else pc
    remaining, current = source_count - consumed, original_source + consumed
    mask = ((0xF7 if new & 1 else 0x7F) if family == INITIAL else
            (0xF1 if new & 1 else 0x1F) if family == NEW else
            (0xF0 if old & 1 else 0x0F))
    machine.write(S + 0xC0, b'\x85\x96\xA7\xB8' + bytes((mask, 0xC9, 0xDA, 0xEB)))
    words = {0x0C: 0xFFFFFFFF if pc == PREFIX else consumed,
             0x1C: target, 0x24: current, 0x28: remaining, 0x30: target,
             0x38: original_source, 0x4C: offset, 0x50: new,
             0x58: new // 2, 0x5C: old, 0x60: new, 0x64: RETURNS[family],
             0xC8: (nibbles + 1) // 2, 0xCC: old // 2,
             0x10C: offset, 0x11C: base, 0x120: offset}
    for relative, value in words.items(): machine.w32(S + relative, value)
    machine.write(S + 0xD8, item.to_bytes(2, 'little') + nibbles.to_bytes(2, 'little'))
    machine.write(0x0316157C, b'\x00\xFF')  # Original caller's range guard, not NOR unlock.
    source_byte = fixture['data'][consumed] if family == QUEUED else mask
    second = fixture['data'][consumed + 1] if family == QUEUED and remaining > 1 else None
    result0 = (source_byte << 8 if pc == PREFIX else current + 1 if pc == UPPER else
               second << 24 if remaining > 1 else 0xA5000000)
    result1 = current - 0x1F if pc == PREFIX else current if pc == LOW else 0
    for register, value in ((0, result0), (1, result1), (2, 0), (3, 1), (4, 0xFFFF),
                            (5, target - 1 if pc == PREFIX else target + consumed),
                            (6, 1), (7, 0), (10, STACK_BASE), (13, S),
                            (14, SAVED_LR if consumed == 0 else 0x3C7E9)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(pc | 1); machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    fixture.update(family=family, pc=pc, parity=parity, original_source=original_source,
                   source_count=source_count, remaining=remaining, current=current,
                   target=target, base=base, new=new, old=old, nibbles=nibbles,
                   item=item, offset=offset, mask=mask)
    return fixture


def unlock_original(machine):
    seed_tail(machine)
    machine.flash.read_only = False
    machine.cpu.set_reg(0, 0x03B84E30); machine.cpu.set_reg(14, 0x50101)
    machine.cpu.branch(0x3C901); until(machine, 0x50100, budget=100, quantum=20)
    assert machine.flash.unlocked == set(range(54))


@pytest.mark.parametrize('count', (1, 2, 3, 10))
@pytest.mark.parametrize('parity', (0, 1))
def test_original_payload_caller_and_complete_writer_preserve_neighbors(
        controlled_library, count, parity):
    """Manual DDCC fragment; its native BL/PUSH/gate/command/return all execute."""
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_ft17(machine, count=count, parity=parity)
    start = fixture['target'] - 1
    before = machine.flash._array(start, count + 2)
    for register, value in ((4, fixture['new'] // 2), (5, fixture['old']),
                            (6, fixture['offset']), (7, fixture['new']), (13, S + 0x68)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B6DEE5)
    until(machine, 0x03B6DEFC, budget=2000, quantum=20)
    expected = bytearray(before)
    for index, byte in enumerate(fixture['data']): expected[index + 1] &= byte
    assert machine.flash._array(start, count + 2) == bytes(expected)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.flash.completed_operations == (count + parity + 1) // 2
    assert machine.flash.pending is None and machine.flash.mode == 'array'
    assert machine.board.interrupts.depth == 0
    assert machine.u32(S + 0x28) == 0
    assert machine.u32(S + 0x24) == fixture['initial'] + count + ((count + parity) & 1)
    records = list(machine.nor_byte_tail.history)
    expected_kinds = ([PREFIX_KIND] + [LOW_KIND] * (count // 2) if parity else
                      [UPPER_KIND] * (count // 2) + ([TAIL_KIND] if count & 1 else []))
    assert [row['kind'] for row in records] == expected_kinds
    assert {row['family'] for row in records} == {lanes.GENERAL_FAMILY}
    assert len(records) == machine.flash.completed_operations
    assert machine.u32(HANDLE + 0x10) == NODE and machine.u32(NODE + 4) == ALLOCATION
    assert machine.read(HANDLE + 0x1C, 2) == b'\x01\0'  # Writer return is not queue retirement.


@pytest.mark.parametrize('family,start,stop', ((INITIAL, 0x03B6DEAA, 0x03B6DEC2),
    (NEW, 0x03B6DF38, 0x03B6DF54), (OLD, 0x03B6DF54, 0x03B6DF80)))
@pytest.mark.parametrize('parity', (0, 1))
def test_original_marker_callers_construct_source_mask_and_native_program(
        controlled_library, family, start, stop, parity):
    machine = controlled_library
    unlock_original(machine)
    fixture = seed_ft17(machine, family=family, parity=parity)
    before = machine.flash._array(fixture['target'] - 1, 3)
    for register, value in ((0, 0), (4, fixture['new'] // 2), (5, fixture['old']),
                            (6, fixture['offset']), (7, fixture['new']), (13, S + 0x68)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(start | 1); until(machine, stop, budget=1000, quantum=20)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.flash._array(fixture['target'] - 1, 3) == bytes((
        before[0], before[1] & fixture['mask'], before[2]))
    assert machine.flash.completed_operations == 1 and machine.flash.pending is None
    assert machine.nor_byte_tail.calls == 1 and machine.board.interrupts.depth == 0
    record = machine.nor_byte_tail.history[-1]
    # Producer metadata is exercised by native code, not used as HLE admission.
    assert record['family'] == lanes.GENERAL_FAMILY
    assert record['kind'] == (PREFIX_KIND if parity else TAIL_KIND)
    assert machine.u32(HANDLE + 0x10) == NODE and machine.read(HANDLE + 0x1C, 2) == b'\x01\0'


@pytest.mark.parametrize('upper', (0x02, 0xE7))
def test_consumed_upper_lane_changes_with_actual_second_payload_byte(controlled_library, monkeypatch, upper):
    machine = controlled_library
    fixture = seed_ft17(machine, count=2, parity=0, data=bytes((0x34, upper)))
    before, read = protected(machine, fixture), machine.read
    def bounded_read(address, size):
        if address < fixture['initial'] + 4 and fixture['initial'] <= address + size - 1:
            assert size == 1 and address in (fixture['initial'], fixture['initial'] + 1)
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        prepared = machine.nor_byte_tail.prepare(UPPER, 2)
        machine.nor_byte_tail.apply(prepared)
    expected = deepcopy(before[0]); expected['shared'][0] = upper; expected['pc'] = UPPER + 2
    assert architecture(machine) == expected
    until(machine, 0x3C5AA, budget=30, quantum=30)
    assert machine.cpu.reg(0) == upper << 8 | 0x34
    assert machine.cpu.cpsr == 0x33 and machine.u32(S + 0x28) == 0


@pytest.mark.parametrize('parity', (0, 1))
@pytest.mark.parametrize('hypothetical', (0, 0xFFFFFFFF))
def test_original_single_byte_merge_discards_hypothetical_odd_load_bits(
        controlled_library, parity, hypothetical):
    machine = controlled_library
    fixture = seed_ft17(machine, family=INITIAL, parity=parity)
    register = 1 if parity else 0
    machine.cpu.set_reg(register, hypothetical)
    machine.cpu.branch((fixture['pc'] + 2) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF0000033)
    until(machine, 0x3C5AA, budget=30, quantum=30)
    assert machine.cpu.reg(0) == ((fixture['mask'] << 8) | 0xFF if parity else
                                 0xFF00 | fixture['mask'])
    # Prefix count1 normalizes a zero remainder through LSLS/LSRS at560/562;
    # the nonprefix tail instead ends with its nonzero source-pointer ADD.
    assert machine.cpu.cpsr == (0x40000033 if parity else 0x33)
    assert machine.nor_byte_tail.calls == 0


@pytest.mark.parametrize('family,parity', ((QUEUED, 0), (INITIAL, 1), (NEW, 1), (OLD, 1)))
def test_assist_reads_no_dead_operand_stack_padding_or_request_padding(
        controlled_library, monkeypatch, family, parity):
    machine = controlled_library
    fixture = seed_ft17(machine, family=family, count=1, parity=parity)
    before, read = protected(machine, fixture), machine.read
    allowed = {S + 0xC4} if family != QUEUED else {fixture['initial']}
    def bounded_read(address, size):
        if address < S + 0xC8 and S + 0xC0 < address + size:
            assert (address, size) == (S + 0xC4, 1)
        assert not (address < fixture['initial'] and fixture['initial'] - 2 < address + size)
        if address < fixture['initial'] + 3 and fixture['initial'] <= address + size - 1:
            assert size == 1 and address in allowed
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(fixture['pc'], 2))
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8]


@pytest.mark.parametrize('changed', ('source-zero-count', 'count-overflow', 'unknown-caller',
    'payload-progress', 'wrong-initial-mask', 'target-formula', 'queue-offset',
    'unlinked-head', 'allocation-free'))
def test_queue_and_marker_catalog_fields_do_not_gate_owned_byte_lane(controlled_library, changed):
    machine = controlled_library
    fixture = seed_ft17(machine, family=INITIAL if changed == 'wrong-initial-mask' else QUEUED,
                        count=3, parity=1)
    if changed == 'source-zero-count': machine.w32(S + 0x13C, 0)
    elif changed == 'count-overflow': machine.w32(S + 0x13C, 0xFFF0)
    elif changed == 'unknown-caller': machine.w32(S + 0x64, 0x03B6E031)
    elif changed == 'payload-progress': machine.w32(S + 0x0C, 0)
    elif changed == 'wrong-initial-mask': machine.write(S + 0xC4, b'\xF1')
    elif changed == 'target-formula': machine.w32(S + 0x11C, fixture['base'] + 2)
    elif changed == 'queue-offset': machine.w32(fixture['queue'] + 4, 1)
    elif changed == 'unlinked-head': machine.w32(HANDLE + 0x10, 0)
    else: machine.write(ALLOCATION - 4, b'\xAE\x3B')
    before = protected(machine, fixture)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(fixture['pc'], 2))
    expected = deepcopy(before[0]); expected['shared'][1] = 0; expected['pc'] = fixture['pc']+2
    after = protected(machine, fixture)
    assert after[0] == expected and after[1:6] == before[1:6] and after[7:] == before[7:]
    assert machine.nor_byte_tail.history[-1]['payload'] is None


@pytest.mark.parametrize('changed', ('consumed-byte', 'initial-marker', 'progress', 'typed-family'))
def test_prepare_apply_revalidates_consumed_data_and_family_before_effect(controlled_library, changed):
    machine = controlled_library
    fixture = seed_ft17(machine, family=INITIAL if changed == 'initial-marker' else QUEUED,
                        count=2, parity=1 if changed == 'initial-marker' else 0)
    prepared = machine.nor_byte_tail.prepare(fixture['pc'], 2)
    if changed == 'consumed-byte': machine.write(fixture['initial'] + 1, b'\xE1')
    elif changed == 'initial-marker': machine.write(S + 0xC4, b'\xF1')
    elif changed == 'progress': machine.w32(S + 0x0C, 2)
    else: prepared['record']['family'] = 1
    before = protected(machine, fixture)
    if changed in {'initial-marker', 'progress'}:
        machine.nor_byte_tail.apply(prepared)
        register = 1 if fixture['pc'] == PREFIX else 0
        result = 0 if fixture['pc'] == PREFIX else fixture['data'][1]
        expected = deepcopy(before[0]); expected['shared'][register] = result; expected['pc'] = fixture['pc']+2
        after = protected(machine, fixture)
        assert after[0] == expected and after[1:6] == before[1:6] and after[7:] == before[7:]
    else:
        with pytest.raises(Trap): machine.nor_byte_tail.apply(prepared)
        assert protected(machine, fixture) == before


@pytest.mark.parametrize('field,value', (('family', 'unknown-source'), ('remaining', True),
                                       ('result', 0x100)))
def test_retired_consumed_upper_journal_checks_typed_scalar_schema(controlled_library, field, value):
    machine = controlled_library
    seed_ft17(machine, count=2, parity=0)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    record = dict(machine.nor_byte_tail.history[-1]); record[field] = value
    machine.nor_byte_tail.history = deque((record,), maxlen=32)
    before = deepcopy(machine.nor_byte_tail.summary())
    with pytest.raises(ValueError): machine.nor_byte_tail.validate_state()
    assert machine.nor_byte_tail.summary() == before


def test_retired_structured_record_never_rereads_expired_stack_queue_or_pool(
        controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    seed_ft17(machine, count=2, parity=0)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(UPPER, 2))
    path = tmp_path / 'structured.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert clone.nor_byte_tail.firmware is None
    clone.write(S, bytes(0x224)); clone.w32(0x2D30, 0)
    clone.write(ALLOCATION - 4, bytes(4)); clone.write(NODE - 4, bytes(4))
    def forbidden(*args): pytest.fail('retired structured record reopened expired live metadata')
    with monkeypatch.context() as patch:
        patch.setattr(clone, 'read', forbidden); clone.nor_byte_tail.validate_state()
    retired = tmp_path / 'expired.ppst'; save_state(clone, retired)
    assert load_state(clone, retired).nor_byte_tail.summary() == clone.nor_byte_tail.summary()


def test_v3_marker_policy_rejects_archive_before_replacement_construction(
        controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_ft17(machine, count=1, parity=1)
    path = tmp_path / 'v3.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(lanes, 'POLICY', 'ot756-owned-nor-byte-lanes-and-markers-v3')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('foreign v3 state reached machine construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine, fixture)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before
