"""Original nibble-marker callers with synthetic live owners, not phone boot."""
from collections import deque
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as markers
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_nor_byte_tail import architecture, seed as seed_tail, S, SAVED_LR
from test_ot756_nor_packed_write import seed_bulk, protected, ALLOCATION, NODE, HANDLE
from test_ot756_flash_execute import until


PC, NEW_RETURN, OLD_RETURN = 0x3C57A, 0x03B6DF55, 0x03B6DF81
NEW_KIND, OLD_KIND = 'count1-new-index-marker-discard', 'count1-old-index-marker-discard'
BASE_OFFSET = 0x630DBC


def seed_marker(machine, *, kind=NEW_KIND, new_index=1, old_index=0, nibbles=2,
                table_offset=BASE_OFFSET, item_bytes=10, request_offset=0,
                identifier=0x2B, flags=0, operation=2):
    """Live metadata is explicit; neither allocation nor past writes are claimed."""
    fixture = seed_bulk(machine, request_offset=request_offset,
                        identifier=identifier, flags=flags, operation=operation)
    index = new_index if kind == NEW_KIND else old_index
    target = 0x02800000 + table_offset + index // 2
    payload = ((0xF1 if index & 1 else 0x1F) if kind == NEW_KIND else
               (0xF0 if index & 1 else 0x0F))
    words = {0x0C: 0, 0x1C: target, 0x24: S + 0xC4, 0x28: 1, 0x30: target,
             0x38: S + 0xC4, 0x4C: request_offset, 0x50: new_index,
             0x58: new_index // 2, 0x5C: old_index, 0x60: new_index,
             0x64: NEW_RETURN if kind == NEW_KIND else OLD_RETURN,
             0xC8: (nibbles + 1) // 2, 0xCC: old_index // 2,
             0x10C: request_offset & 0xFFFF, 0x11C: table_offset,
             0x120: request_offset}
    for offset, value in words.items(): machine.w32(S + offset, value)
    machine.write(S + 0xD8, item_bytes.to_bytes(2, 'little') + nibbles.to_bytes(2, 'little'))
    machine.write(S + 0xC0, b'\x85\x96\xA7\xB8' + bytes((payload, 0xC9, 0xDA, 0xEB)))
    machine.write(0x0316157C, b'\x00\xFF')  # Original partition range guard, not NOR unlock.
    for reg, value in ((0, S + 0xC5), (1, 0), (2, 0), (3, 1), (4, 0xFFFF),
                       (5, target), (6, 1), (7, 0), (13, S), (14, SAVED_LR)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(PC | 1); machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    fixture.update(kind=kind, marker_index=index, new_index=new_index, old_index=old_index,
                   nibbles=nibbles, table_offset=table_offset, item_bytes=item_bytes,
                   request_offset=request_offset, target=target, payload=payload)
    return fixture


def assert_compatibility_only(machine, fixture, before):
    expected=deepcopy(before[0]); expected['shared'][0]=0; expected['pc']=PC+2
    after=protected(machine, fixture)
    assert after[0]==expected and after[1:6]==before[1:6] and after[7:]==before[7:]
    record=machine.nor_byte_tail.history[-1]
    assert record['family']==markers.GENERAL_FAMILY and record['payload'] is None
    assert record['kind']==markers.TAIL_KIND and record['result']==0


@pytest.mark.parametrize('kind,new_index,old_index,nibbles', (
    (NEW_KIND, 1, 0, 2), (NEW_KIND, 4, 0, 5),
    (OLD_KIND, 1, 0, 2), (OLD_KIND, 1, 4, 6), (OLD_KIND, 1, 5, 6),
))
def test_marker_dead_lane_reads_no_payload_or_outer_metadata(
        controlled_library, monkeypatch, kind, new_index, old_index, nibbles):
    machine = controlled_library
    fixture = seed_marker(machine, kind=kind, new_index=new_index,
                          old_index=old_index, nibbles=nibbles)
    before, read = protected(machine, fixture), machine.read
    def sparse_read(address, size):
        if address < S + 0xC8 and S + 0xC0 < address + size:
            pytest.fail('dead marker load sampled payload/padding')
        assert not (address < fixture['initial'] and fixture['initial'] - 2 < address + size)
        return read(address, size)
    def forbidden(*args, **kwargs): pytest.fail('marker assist performed guest/cache/NOR work')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', sparse_read)
        patch.setattr(machine.cpu, 'memory_read', forbidden)
        patch.setattr(machine.memory, 'write', forbidden)
        patch.setattr(machine.memory, 'write_code', forbidden)
        patch.setattr(machine.uc, 'ctl_remove_cache', forbidden)
        patch.setattr(machine.flash, 'read', forbidden); patch.setattr(machine.flash, 'write', forbidden)
        prepared = machine.nor_byte_tail.prepare(PC, 2)
        assert architecture(machine) == before[0] and machine.nor_byte_tail.calls == 0
        machine.nor_byte_tail.apply(prepared)
    expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = PC + 2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8] and machine.rom_library.summary() == before[7]
    record = machine.nor_byte_tail.history[-1]
    assert record['family'] == markers.GENERAL_FAMILY
    assert record['kind'] == 'count1-tail-discard' and record['result'] == 0
    assert record['payload'] is None and record['buffer'] == S+0xC4
    assert record['remaining'] == 1 and set(record) == markers.GENERAL_HISTORY_KEYS
    machine.nor_byte_tail.validate_state(); json.dumps(machine.nor_byte_tail.summary())


@pytest.mark.parametrize('kind', (NEW_KIND, OLD_KIND))
def test_coherent_nonzero_request_offset_fits_marker_item(controlled_library, kind):
    machine = controlled_library
    fixture = seed_marker(machine, kind=kind, request_offset=6, item_bytes=16,
                          identifier=0x32, flags=3, operation=8)
    before = protected(machine, fixture)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PC, 2))
    expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = PC + 2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8]
    record = machine.nor_byte_tail.history[-1]
    assert record['family'] == markers.GENERAL_FAMILY
    assert record['buffer'] == S+0xC4 and record['payload'] is None
    assert machine.u32(fixture['queue'] + 4) == machine.u32(S + 0x120) == 6


@pytest.mark.parametrize('changed', (
    'wrong-mask', 'same-index', 'new-zero', 'new-outside-table', 'old-outside-table',
    'new-half', 'old-half', 'nibble-ceiling', 'item-size', 'request-end',
    'request-zero-extension', 'table-extent', 'odd-target', 'bulk-origin',
    'head-unlinked', 'node-freed', 'source-freed', 'ancestor-return', 'other-marker-return',
    'queue-offset-frame', 'queue-identifier-frame', 'queue-flags-frame',
    'queue-operation-frame',
))
def test_marker_catalog_fields_are_independent_but_invalid_inner_target_rejects(controlled_library, changed):
    machine = controlled_library
    fixture = seed_marker(machine)
    if changed == 'wrong-mask': machine.write(S + 0xC4, b'\x1F')
    elif changed == 'same-index': machine.w32(S + 0x5C, 1)
    elif changed == 'new-zero': machine.w32(S + 0x50, 0); machine.w32(S + 0x60, 0)
    elif changed == 'new-outside-table': machine.write(S + 0xDA, b'\x01\0')
    elif changed == 'old-outside-table': machine.w32(S + 0x5C, 2)
    elif changed == 'new-half': machine.w32(S + 0x58, 2)
    elif changed == 'old-half': machine.w32(S + 0xCC, 2)
    elif changed == 'nibble-ceiling': machine.w32(S + 0xC8, 2)
    elif changed == 'item-size': machine.write(S + 0xD8, b'\0\0')
    elif changed == 'request-end':
        machine.w32(S + 0x4C, 1); machine.w32(S + 0x120, 1); machine.w32(S + 0x10C, 1)
        machine.w32(fixture['queue'] + 4, 1)  # Keep Q coherent: reject the item extent itself.
    elif changed == 'request-zero-extension': machine.w32(S + 0x10C, 1)
    elif changed == 'table-extent': machine.w32(S + 0x11C, 0x6BFFFF)
    elif changed == 'odd-target':
        for offset in (0x1C, 0x30): machine.w32(S + offset, fixture['target'] + 1)
        machine.cpu.set_reg(5, fixture['target'] + 1)
    elif changed == 'bulk-origin': machine.w32(S + 0x114, fixture['initial'] + 4)
    elif changed == 'head-unlinked': machine.w32(HANDLE + 0x10, 0)
    elif changed == 'node-freed': machine.write(NODE - 4, b'\xAA\x3B')
    elif changed == 'source-freed': machine.write(ALLOCATION - 4, b'\xAE\x3B')
    elif changed == 'ancestor-return': machine.w32(S + 0x134, 0x03B6FD7B)
    elif changed == 'queue-offset-frame': machine.w32(fixture['queue'] + 4, 1)
    elif changed == 'queue-identifier-frame': machine.write(fixture['queue'] + 8, b'\x2C\0')
    elif changed == 'queue-flags-frame': machine.write(fixture['queue'] + 0xD, b'\x01')
    elif changed == 'queue-operation-frame': machine.w32(S + 0x1E0, 8)
    else: machine.w32(S + 0x64, 0x03B6DF55 + 2)
    before = protected(machine, fixture)
    if changed == 'odd-target':
        with pytest.raises(Trap): machine.nor_byte_tail.prepare(PC, 2)
        assert protected(machine, fixture) == before
    else:
        machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PC, 2))
        assert_compatibility_only(machine, fixture, before)


def test_old_marker_error_mask_is_opaque_to_the_discarded_load(controlled_library):
    machine = controlled_library
    fixture = seed_marker(machine, kind=OLD_KIND)
    # With different nibbles in one byte, error-path new-index F0 differs from
    # the normal old-index0 mask0F, even though the physical target is identical.
    machine.write(S + 0xC4, b'\xF0')
    before = protected(machine, fixture)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PC, 2))
    assert_compatibility_only(machine, fixture, before)


@pytest.mark.parametrize('changed', ('payload', 'index', 'queue', 'typed-packet'))
def test_marker_prepare_apply_ignores_opaque_catalog_but_rejects_forged_packet(controlled_library, changed):
    machine = controlled_library
    fixture = seed_marker(machine)
    prepared = machine.nor_byte_tail.prepare(PC, 2)
    if changed == 'payload': machine.write(S + 0xC4, b'\x1F')
    elif changed == 'index': machine.w32(S + 0x60, 4)
    elif changed == 'queue': machine.w32(NODE + 4, ALLOCATION + 4)
    else: prepared['record']['remaining'] = float(prepared['record']['remaining'])
    before = protected(machine, fixture)
    if changed == 'typed-packet':
        with pytest.raises(Trap): machine.nor_byte_tail.apply(prepared)
        assert protected(machine, fixture) == before
    else:
        machine.nor_byte_tail.apply(prepared)
        assert_compatibility_only(machine, fixture, before)


def test_original_new_and_old_caller_instructions_construct_and_program_their_markers(controlled_library):
    """Manual DDCC fragment with synthetic queue ownership; no full boot claim."""
    machine = seed_tail(controlled_library)
    machine.flash.read_only = False
    machine.cpu.set_reg(0, 0x03B84E30); machine.cpu.set_reg(14, 0x50101)
    machine.cpu.branch(0x3C901); until(machine, 0x50100, budget=100, quantum=20)
    fixture = seed_marker(machine)
    before = machine.flash._array(fixture['target'], 2)
    # Resume original DDCC instructions before they construct a mask/source,
    # form the target, execute BL and build all three native inner frames.
    for reg, value in ((0, 0), (4, fixture['new_index'] // 2),
                       (5, fixture['old_index']), (6, 0), (7, fixture['new_index']), (13, S + 0x68)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(0x03B6DF39)
    until(machine, 0x03B6DF54, budget=1000, quantum=20)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.flash.completed_operations == 1 and machine.nor_byte_tail.calls == 1
    assert machine.read(S + 0xC4, 1) == b'\xF1' and machine.u32(S + 0x64) == NEW_RETURN
    assert machine.flash._array(fixture['target'], 2) == bytes((before[0] & 0xF1, before[1]))
    until(machine, 0x03B6DF80, budget=1000, quantum=20)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x68
    assert machine.flash.completed_operations == 2 and machine.nor_byte_tail.calls == 2
    assert machine.read(S + 0xC4, 1) == b'\x0F' and machine.u32(S + 0x64) == OLD_RETURN
    assert machine.flash._array(fixture['target'], 2) == bytes((before[0] & 0x01, before[1]))
    assert [r['family'] for r in machine.nor_byte_tail.history] == [markers.GENERAL_FAMILY]*2
    assert [r['kind'] for r in machine.nor_byte_tail.history] == ['count1-tail-discard'] * 2
    assert machine.u32(HANDLE + 0x10) == NODE and machine.u32(NODE + 4) == ALLOCATION
    assert machine.read(HANDLE + 0x1C, 2) == b'\x01\0'  # Q has not retired.


@pytest.mark.parametrize('field,value', (('remaining', 1.0), ('program_mode', 2),
                                         ('target', 0x02EC0000)))
def test_marker_retired_history_requires_typed_scalar_relationships(controlled_library, field, value):
    machine = controlled_library
    seed_marker(machine)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PC, 2))
    record = dict(machine.nor_byte_tail.history[-1]); record[field] = value
    machine.nor_byte_tail.history = deque((record,), maxlen=32)
    before = deepcopy(machine.nor_byte_tail.summary())
    with pytest.raises(ValueError): machine.nor_byte_tail.validate_state()
    assert machine.nor_byte_tail.summary() == before


def test_marker_archive_rebuilds_cache_and_retired_record_never_reopens_expired_owners(
        controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_marker(machine)
    machine.nor_byte_tail.prepare(PC, 2)
    path = tmp_path / 'marker-boundary.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert clone.nor_byte_tail.firmware is None
    clone.nor_byte_tail.apply(clone.nor_byte_tail.prepare(PC, 2))
    record = dict(clone.nor_byte_tail.history[-1])
    clone.nor_byte_tail.calls = 40
    clone.nor_byte_tail.history = deque((dict(record) for _ in range(32)), maxlen=32)
    clone.write(S, bytes(0x224)); clone.w32(0x2D30, 0)
    clone.write(ALLOCATION - 4, bytes(4)); clone.write(NODE - 4, bytes(4))
    def forbidden(*args): pytest.fail('retired marker reopened expired guest ownership')
    with monkeypatch.context() as patch:
        patch.setattr(clone, 'read', forbidden); clone.nor_byte_tail.validate_state()
    retired = tmp_path / 'marker-retired.ppst'; save_state(clone, retired)
    restored = load_state(clone, retired)
    assert restored.nor_byte_tail.summary() == clone.nor_byte_tail.summary()


def test_v2_byte_lanes_policy_rejects_before_adoption(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_marker(machine)
    path = tmp_path / 'marker-old-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(markers, 'POLICY', 'ot756-owned-nor-byte-lanes-v2'); save_state(machine, path)
    def forbidden(*args): pytest.fail('old marker policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine, fixture)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before
